"""Automated unit and integration tests for the Digital Library DBMS."""

from __future__ import annotations

import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from library_db.cli import main as cli_main
from library_db.db import init_db
from library_db.services import (
    LibraryError,
    add_book,
    add_book_copy,
    cancel_reservation,
    expire_stale_holds,
    generate_utilization_report,
    get_borrowing_history,
    get_member_summary,
    identify_overdue_books,
    issue_book,
    list_fines,
    pay_fine,
    place_reservation,
    register_member,
    renew_loan,
    return_book,
    search_catalog,
    waive_fine,
)


class DigitalLibraryDBMSTest(unittest.TestCase):
    def setUp(self) -> None:
        self.conn = init_db(":memory:", seed=True)

    def tearDown(self) -> None:
        self.conn.close()

    def test_schema_integrity_and_foreign_keys(self) -> None:
        integrity = self.conn.execute("PRAGMA integrity_check;").fetchone()[0]
        fk_violations = self.conn.execute("PRAGMA foreign_key_check;").fetchall()
        self.assertEqual(integrity, "ok")
        self.assertEqual(fk_violations, [])

        tables = {
            r[0]
            for r in self.conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
        expected_tables = {
            "membership_tiers",
            "members",
            "publishers",
            "authors",
            "categories",
            "books",
            "book_authors",
            "book_categories",
            "book_copies",
            "loans",
            "reservations",
            "fines",
            "circulation_audit_log",
        }
        self.assertTrue(expected_tables.issubset(tables))

    def test_catalog_search_and_availability(self) -> None:
        results = search_catalog(self.conn, query="Database")
        titles = {r["title"] for r in results}
        self.assertIn("Database System Concepts", titles)
        self.assertIn("Database Internals", titles)

        ebooks = search_catalog(self.conn, resource_format="EBOOK", available_only=True)
        self.assertEqual(len(ebooks), 2)
        for row in ebooks:
            self.assertGreater(row["circulatable_available_copies"], 0)

    def test_issue_and_on_time_return_lifecycle(self) -> None:
        # Book 7 (Introduction to Linear Algebra) has 2 available copies
        loan = issue_book(self.conn, member_id=2, book_id=7)
        self.assertEqual(loan["effective_status"], "ACTIVE")

        copy_row = self.conn.execute(
            "SELECT availability_status FROM book_copies WHERE copy_id = ?",
            (loan["copy_id"],),
        ).fetchone()
        self.assertEqual(copy_row["availability_status"], "ISSUED")

        ret = return_book(self.conn, loan["loan_id"], return_condition="GOOD")
        self.assertEqual(ret["loan"]["effective_status"], "RETURNED")
        self.assertEqual(ret["fines_assessed"], [])

        copy_after = self.conn.execute(
            "SELECT availability_status FROM book_copies WHERE copy_id = ?",
            (loan["copy_id"],),
        ).fetchone()
        self.assertEqual(copy_after["availability_status"], "AVAILABLE")

        history = get_borrowing_history(self.conn, member_id=2)
        self.assertTrue(any(h["loan_id"] == loan["loan_id"] for h in history))

    def test_reference_only_and_already_issued_copies_blocked(self) -> None:
        # copy_id=3 is a reference-only copy of Database System Concepts
        with self.assertRaises(LibraryError):
            issue_book(self.conn, member_id=2, copy_id=3)

        # copy_id=1 is already issued in seed data
        with self.assertRaises(LibraryError):
            issue_book(self.conn, member_id=5, copy_id=1)

    def test_member_status_expiry_and_concurrent_loan_limit(self) -> None:
        # Member 9 is EXPIRED, Member 10 is SUSPENDED
        with self.assertRaises(LibraryError):
            issue_book(self.conn, member_id=9, book_id=7)
        with self.assertRaises(LibraryError):
            issue_book(self.conn, member_id=10, book_id=7)

        # Register a PUBLIC member (max_concurrent_loans = 3)
        public_member = register_member(
            self.conn,
            card_number="LIB-TEST-9001",
            full_name="Test Public Patron",
            email="patron@example.org",
            tier_name="PUBLIC",
        )
        mid = public_member["member_id"]
        issue_book(self.conn, member_id=mid, copy_id=13)
        issue_book(self.conn, member_id=mid, copy_id=14)
        issue_book(self.conn, member_id=mid, copy_id=15)

        # 4th concurrent loan must be blocked by trg_validate_loan_insert
        with self.assertRaises(LibraryError):
            issue_book(self.conn, member_id=mid, copy_id=16)

    def test_overdue_identification_auto_fine_and_fine_cap_block(self) -> None:
        overdue = identify_overdue_books(self.conn)
        self.assertGreaterEqual(len(overdue), 3)

        # Issue copy 15 to a PUBLIC member ($1.00/day, max unpaid limit $15.00) 30 days ago
        m = register_member(
            self.conn,
            card_number="LIB-TEST-9002",
            full_name="Late Borrower",
            email="late@example.org",
            tier_name="PUBLIC",
        )
        mid = m["member_id"]
        issue_day = (date.today() - timedelta(days=34)).isoformat()
        loan = issue_book(self.conn, member_id=mid, copy_id=15, issue_date=issue_day)
        # Due date was 34 - 14 = 20 days ago -> returning today yields $20.00 fine (> $15 cap)
        res = return_book(self.conn, loan["loan_id"])
        self.assertEqual(len(res["fines_assessed"]), 1)
        fine = res["fines_assessed"][0]
        self.assertEqual(fine["days_overdue"], 20)
        self.assertAlmostEqual(fine["amount"], 20.00, places=2)
        self.assertEqual(fine["status"], "UNPAID")

        # Member is now blocked from borrowing because $20.00 > $15.00 cap
        with self.assertRaises(LibraryError):
            issue_book(self.conn, member_id=mid, copy_id=16)

        # Partial payment of $10 brings balance to $10.00 <= $15.00 cap -> borrowing allowed again
        partial = pay_fine(self.conn, fine["fine_id"], 10.00, payment_method="ONLINE")
        self.assertEqual(partial["status"], "PARTIAL")
        new_loan = issue_book(self.conn, member_id=mid, copy_id=16)
        self.assertEqual(new_loan["effective_status"], "ACTIVE")

    def test_fine_payment_validation_and_waiver(self) -> None:
        unpaid = list_fines(self.conn, member_id=7, unpaid_only=True)
        self.assertEqual(len(unpaid), 1)
        fine_id = unpaid[0]["fine_id"]

        # Overpayment rejected
        with self.assertRaises(LibraryError):
            pay_fine(self.conn, fine_id, 999.00)

        # Waive fine
        waived = waive_fine(self.conn, fine_id, reason="First-time amnesty")
        self.assertEqual(waived["status"], "WAIVED")
        self.assertEqual(waived["waived_reason"], "First-time amnesty")

        summary = get_member_summary(self.conn, member_id=7)
        self.assertAlmostEqual(summary["unpaid_fines"], 0.00, places=2)
        self.assertAlmostEqual(summary["total_fines_waived"], 4.00, places=2)

    def test_reservation_fifo_promotion_hold_expiration_and_pickup(self) -> None:
        # Book 2 (Designing Data-Intensive Applications) has copies 4 & 5 issued,
        # and seeded waitlist: #1 Aarav (member 1), #2 Priya (member 5).
        # Add #3 Dr. David Kim (member 6)
        r3 = place_reservation(self.conn, book_id=2, member_id=6)
        self.assertEqual(r3["queue_position"], 3)

        # Cannot reserve a book that already has available copies (book 7)
        with self.assertRaises(LibraryError):
            place_reservation(self.conn, book_id=7, member_id=5)

        # Return loan 8 (copy 4 of book 2) -> should automatically promote reservation 1 (member 1)
        ret = return_book(self.conn, loan_id=8)
        self.assertIsNotNone(ret["promoted_reservation"])
        self.assertEqual(ret["promoted_reservation"]["member_id"], 1)

        copy4 = self.conn.execute(
            "SELECT availability_status FROM book_copies WHERE copy_id = 4"
        ).fetchone()
        self.assertEqual(copy4["availability_status"], "RESERVED")

        # Another member (member 8) cannot check out the copy held for member 1
        with self.assertRaises(LibraryError):
            issue_book(self.conn, member_id=8, copy_id=4)

        # Simulate hold expiration 4 days into the future -> expires res 1, promotes res 2 (member 5)
        future_ts = (datetime.now() + timedelta(days=4)).strftime("%Y-%m-%d %H:%M:%S")
        expired = expire_stale_holds(self.conn, as_of=future_ts)
        self.assertEqual(len(expired), 1)
        self.assertEqual(expired[0]["expired_reservation_id"], 1)
        self.assertEqual(expired[0]["promoted_reservation_id"], 2)

        # Member 5 checks out book 2 -> automatically uses held copy 4 and marks reservation 2 FULFILLED
        loan = issue_book(self.conn, member_id=5, book_id=2)
        self.assertEqual(loan["copy_id"], 4)
        res2 = self.conn.execute(
            "SELECT status FROM reservations WHERE reservation_id = 2"
        ).fetchone()
        self.assertEqual(res2["status"], "FULFILLED")

        # Cancel remaining pending reservation 3
        cancelled = cancel_reservation(self.conn, r3["reservation_id"])
        self.assertEqual(cancelled["status"], "CANCELLED")

    def test_renewal_rules(self) -> None:
        # Loan 8 is for book 2 which has PENDING reservations -> renewal blocked
        with self.assertRaises(LibraryError):
            renew_loan(self.conn, 8)

        # Loan 10 is overdue -> renewal blocked
        with self.assertRaises(LibraryError):
            renew_loan(self.conn, 10)

        # Loan 13 is for book 5 (no pending reservations, not overdue) -> renewal succeeds
        renewed = renew_loan(self.conn, 13)
        self.assertEqual(renewed["renewal_count"], 1)

    def test_damaged_and_lost_return_handling(self) -> None:
        loan_a = issue_book(self.conn, member_id=4, copy_id=17)
        res_dmg = return_book(
            self.conn,
            loan_a["loan_id"],
            return_condition="DAMAGED",
            damage_or_lost_fine=15.00,
            notes="Water damage on cover",
        )
        self.assertEqual(len(res_dmg["fines_assessed"]), 1)
        self.assertEqual(res_dmg["fines_assessed"][0]["fine_reason"], "DAMAGED")
        copy17 = self.conn.execute(
            "SELECT availability_status, condition_status FROM book_copies WHERE copy_id = 17"
        ).fetchone()
        self.assertEqual(copy17["availability_status"], "MAINTENANCE")
        self.assertEqual(copy17["condition_status"], "DAMAGED")

        loan_b = issue_book(self.conn, member_id=4, copy_id=18)
        res_lost = return_book(
            self.conn,
            loan_b["loan_id"],
            return_condition="LOST",
            damage_or_lost_fine=45.00,
        )
        self.assertEqual(res_lost["loan"]["effective_status"], "LOST")
        copy18 = self.conn.execute(
            "SELECT availability_status FROM book_copies WHERE copy_id = 18"
        ).fetchone()
        self.assertEqual(copy18["availability_status"], "LOST")

    def test_add_book_copy_and_utilization_report(self) -> None:
        book = add_book(
            self.conn,
            isbn="978-1111111111",
            title="Distributed Systems Principles",
            publisher_id=1,
            publication_year=2025,
            author_ids=[4],
            category_ids=[2, 1],
            resource_format="PHYSICAL",
        )
        copy = add_book_copy(
            self.conn,
            book_id=book["book_id"],
            accession_number="ACC-9999",
            barcode="BC-999999",
            shelf_location="CS-NEW-01",
        )
        self.assertEqual(copy["availability_status"], "AVAILABLE")

        report = generate_utilization_report(self.conn)
        self.assertEqual(report["overview"]["total_titles"], 11)
        self.assertGreater(report["overview"]["total_lifetime_loans"], 0)
        self.assertGreater(len(report["by_category"]), 0)
        self.assertGreater(len(report["by_format"]), 0)

    def test_cli_end_to_end_smoke(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            db_file = Path(tmpdir) / "cli_test.db"
            self.assertEqual(cli_main(["--db", str(db_file), "init"]), 0)
            self.assertEqual(cli_main(["--db", str(db_file), "search", "-q", "Algorithms"]), 0)
            self.assertEqual(cli_main(["--db", str(db_file), "overdue"]), 0)
            self.assertEqual(cli_main(["--db", str(db_file), "report"]), 0)
            self.assertEqual(
                cli_main(["--db", str(db_file), "issue", "--book-id", "7", "--member-id", "2"]),
                0,
            )


if __name__ == "__main__":
    unittest.main()

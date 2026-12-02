"""Command-line interface for the Digital Library Management System."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

from .db import DEFAULT_DB_PATH, get_connection, init_db
from .services import (
    LibraryError,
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
    renew_loan,
    return_book,
    search_catalog,
    waive_fine,
)


def _print_table(rows: list[dict[str, Any]], columns: list[tuple[str, str]]) -> None:
    """Render a simple ASCII table for CLI output."""
    if not rows:
        print("(no records)")
        return
    headers = [label for _, label in columns]
    keys = [key for key, _ in columns]
    widths = [len(h) for h in headers]
    formatted_rows: list[list[str]] = []

    for row in rows:
        vals: list[str] = []
        for idx, key in enumerate(keys):
            raw = row.get(key)
            text = "-" if raw is None else str(raw)
            if len(text) > 42:
                text = text[:39] + "..."
            widths[idx] = max(widths[idx], len(text))
            vals.append(text)
        formatted_rows.append(vals)

    header_line = " | ".join(h.ljust(widths[i]) for i, h in enumerate(headers))
    sep_line = "-+-".join("-" * widths[i] for i in range(len(headers)))
    print(header_line)
    print(sep_line)
    for vals in formatted_rows:
        print(" | ".join(v.ljust(widths[i]) for i, v in enumerate(vals)))


def _ensure_db(db_path: Path) -> None:
    if not db_path.exists():
        conn = init_db(db_path, seed=True)
        conn.close()


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="library-cli",
        description="Digital Library and Resource Circulation Management System CLI",
    )
    parser.add_argument(
        "--db",
        type=Path,
        default=DEFAULT_DB_PATH,
        help=f"Path to SQLite database (default: {DEFAULT_DB_PATH})",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init", help="Initialize or reset the SQLite database")
    p_init.add_argument("--no-seed", action="store_true", help="Create schema without sample data")

    p_search = sub.add_parser("search", help="Search catalog and resource availability")
    p_search.add_argument("-q", "--query", help="Search title, ISBN, author, or publisher")
    p_search.add_argument("-c", "--category", help="Filter by primary category")
    p_search.add_argument("-f", "--format", dest="resource_format", help="PHYSICAL, EBOOK, AUDIOBOOK, REFERENCE")
    p_search.add_argument("--available-only", action="store_true", help="Only show books with available copies")

    p_issue = sub.add_parser("issue", help="Issue a book or specific copy to a member")
    p_issue.add_argument("--member-id", type=int, required=True)
    p_issue.add_argument("--book-id", type=int)
    p_issue.add_argument("--copy-id", type=int)

    p_renew = sub.add_parser("renew", help="Renew an active loan")
    p_renew.add_argument("--loan-id", type=int, required=True)

    p_return = sub.add_parser("return", help="Return a borrowed copy")
    p_return.add_argument("--loan-id", type=int, required=True)
    p_return.add_argument("--condition", default="GOOD", help="NEW, GOOD, FAIR, DAMAGED, LOST")
    p_return.add_argument("--damage-fine", type=float, default=0.0)

    p_reserve = sub.add_parser("reserve", help="Place a waitlist reservation on a book")
    p_reserve.add_argument("--book-id", type=int, required=True)
    p_reserve.add_argument("--member-id", type=int, required=True)

    p_cancel = sub.add_parser("cancel-reservation", help="Cancel a reservation")
    p_cancel.add_argument("--reservation-id", type=int, required=True)

    sub.add_parser("expire-holds", help="Expire stale READY_FOR_PICKUP reservations")
    sub.add_parser("overdue", help="List currently overdue books and accrued fine estimates")

    p_fines = sub.add_parser("fines", help="List fines")
    p_fines.add_argument("--member-id", type=int)
    p_fines.add_argument("--unpaid-only", action="store_true")

    p_pay = sub.add_parser("pay-fine", help="Pay a fine (full or partial)")
    p_pay.add_argument("--fine-id", type=int, required=True)
    p_pay.add_argument("--amount", type=float, required=True)
    p_pay.add_argument("--method", default="CARD", help="CASH, CARD, ONLINE")

    p_waive = sub.add_parser("waive-fine", help="Waive an unpaid fine")
    p_waive.add_argument("--fine-id", type=int, required=True)
    p_waive.add_argument("--reason", required=True)

    p_hist = sub.add_parser("history", help="View borrowing history")
    p_hist.add_argument("--member-id", type=int)
    p_hist.add_argument("--book-id", type=int)
    p_hist.add_argument("--limit", type=int, default=25)

    p_member = sub.add_parser("member", help="Inspect member summary and standing")
    p_member.add_argument("--member-id", type=int)
    p_member.add_argument("--card-number")

    sub.add_parser("report", help="Generate full library utilization report")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    if args.command == "init":
        conn = init_db(args.db, seed=not args.no_seed)
        conn.close()
        print(f"Database initialized at {args.db} (seeded={not args.no_seed}).")
        return 0

    _ensure_db(args.db)
    conn = get_connection(args.db)
    try:
        if args.command == "search":
            rows = search_catalog(
                conn,
                query=args.query,
                category=args.category,
                resource_format=args.resource_format,
                available_only=args.available_only,
            )
            _print_table(
                rows,
                [
                    ("book_id", "ID"),
                    ("title", "Title"),
                    ("authors", "Authors"),
                    ("resource_format", "Format"),
                    ("primary_category", "Category"),
                    ("circulatable_available_copies", "Avail"),
                    ("issued_copies", "Issued"),
                    ("active_reservations", "Waitlist"),
                    ("availability_summary", "Status"),
                ],
            )
        elif args.command == "issue":
            loan = issue_book(
                conn, member_id=args.member_id, copy_id=args.copy_id, book_id=args.book_id
            )
            print(
                f"Issued loan_id={loan['loan_id']}: '{loan['book_title']}' "
                f"(copy {loan['accession_number']}) to {loan['member_name']}, due {loan['due_date']}."
            )
        elif args.command == "renew":
            loan = renew_loan(conn, args.loan_id)
            print(
                f"Renewed loan_id={loan['loan_id']}: new due_date={loan['due_date']} "
                f"(renewals={loan['renewal_count']})."
            )
        elif args.command == "return":
            res = return_book(
                conn,
                args.loan_id,
                return_condition=args.condition,
                damage_or_lost_fine=args.damage_fine,
            )
            loan = res["loan"]
            print(f"Returned loan_id={loan['loan_id']} ('{loan['book_title']}'), status={loan['effective_status']}.")
            if res["fines_assessed"]:
                for f in res["fines_assessed"]:
                    print(f"  -> Fine assessed: fine_id={f['fine_id']} reason={f['fine_reason']} amount=${f['amount']:.2f}")
            if res["promoted_reservation"]:
                pr = res["promoted_reservation"]
                print(
                    f"  -> Promoted reservation_id={pr['reservation_id']} for member_id={pr['member_id']} "
                    f"(pickup expires {pr['expires_at']})."
                )
        elif args.command == "reserve":
            r = place_reservation(conn, book_id=args.book_id, member_id=args.member_id)
            print(
                f"Reservation placed: reservation_id={r['reservation_id']}, "
                f"book='{r['book_title']}', queue_position={r['queue_position']}."
            )
        elif args.command == "cancel-reservation":
            res = cancel_reservation(conn, args.reservation_id)
            print(f"Reservation {res['reservation_id']} cancelled (promoted={res['promoted_reservation_id']}).")
        elif args.command == "expire-holds":
            expired = expire_stale_holds(conn)
            print(f"Expired {len(expired)} stale hold(s).")
        elif args.command == "overdue":
            rows = identify_overdue_books(conn)
            _print_table(
                rows,
                [
                    ("loan_id", "Loan"),
                    ("card_number", "Card"),
                    ("member_name", "Member"),
                    ("book_title", "Book"),
                    ("due_date", "Due Date"),
                    ("days_overdue", "Days Late"),
                    ("accrued_fine_estimate", "Est. Fine ($)"),
                ],
            )
        elif args.command == "fines":
            rows = list_fines(conn, member_id=args.member_id, unpaid_only=args.unpaid_only)
            _print_table(
                rows,
                [
                    ("fine_id", "ID"),
                    ("card_number", "Card"),
                    ("member_name", "Member"),
                    ("book_title", "Book"),
                    ("fine_reason", "Reason"),
                    ("amount", "Amount"),
                    ("amount_paid", "Paid"),
                    ("balance_due", "Balance"),
                    ("status", "Status"),
                ],
            )
        elif args.command == "pay-fine":
            f = pay_fine(conn, args.fine_id, args.amount, payment_method=args.method)
            print(f"Fine {f['fine_id']} updated: paid=${f['amount_paid']:.2f}/${f['amount']:.2f}, status={f['status']}.")
        elif args.command == "waive-fine":
            f = waive_fine(conn, args.fine_id, args.reason)
            print(f"Fine {f['fine_id']} waived: reason='{f['waived_reason']}'.")
        elif args.command == "history":
            rows = get_borrowing_history(
                conn, member_id=args.member_id, book_id=args.book_id, limit=args.limit
            )
            _print_table(
                rows,
                [
                    ("loan_id", "Loan"),
                    ("member_name", "Member"),
                    ("book_title", "Book"),
                    ("issued_at", "Issued"),
                    ("due_date", "Due"),
                    ("returned_at", "Returned"),
                    ("effective_status", "Status"),
                    ("total_fine_assessed", "Fine ($)"),
                ],
            )
        elif args.command == "member":
            m = get_member_summary(conn, member_id=args.member_id, card_number=args.card_number)
            for k, v in m.items():
                print(f"{k}: {v}")
        elif args.command == "report":
            rep = generate_utilization_report(conn)
            ov = rep["overview"]
            print("=== LIBRARY UTILIZATION REPORT ===")
            print(
                f"Titles: {ov['total_titles']} | Copies: {ov['total_copies']} "
                f"(Avail: {ov['available_circulatable_copies']}, Issued: {ov['currently_issued_copies']}, "
                f"Reserved: {ov['currently_reserved_copies']})"
            )
            print(
                f"Active Members: {ov['active_members']} | Lifetime Loans: {ov['total_lifetime_loans']} | "
                f"Active Loans: {ov['active_loans']} | Overdue: {ov['overdue_loans']} | "
                f"Active Waitlist: {ov['active_reservations']}"
            )
            print(
                f"Fines Assessed: ${ov['total_fines_assessed']:.2f} | "
                f"Collected: ${ov['total_fines_collected']:.2f} | "
                f"Outstanding: ${ov['total_fines_outstanding']:.2f}\n"
            )
            print("-- Category Utilization --")
            _print_table(
                rep["by_category"],
                [
                    ("category_name", "Category"),
                    ("distinct_titles", "Titles"),
                    ("total_copies", "Copies"),
                    ("total_loans", "Loans"),
                    ("active_loans", "Active"),
                    ("overdue_loans", "Overdue"),
                    ("avg_loan_duration_days", "Avg Days"),
                    ("turnover_rate_per_copy", "Turnover"),
                ],
            )
            print("\n-- Top Borrowed Books --")
            _print_table(
                rep["top_books"],
                [
                    ("book_id", "ID"),
                    ("title", "Title"),
                    ("resource_format", "Format"),
                    ("copy_count", "Copies"),
                    ("total_borrows", "Borrows"),
                    ("waitlist_count", "Waitlist"),
                ],
            )
    except LibraryError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    finally:
        conn.close()
    return 0

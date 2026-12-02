"""Transactional domain services for the Digital Library Management System."""

from __future__ import annotations

import sqlite3
from datetime import date, datetime, timedelta
from typing import Any

from .db import transaction


class LibraryError(Exception):
    """Raised when a library business rule or database invariant is violated."""


def _rows_to_dicts(rows: list[sqlite3.Row]) -> list[dict[str, Any]]:
    return [dict(row) for row in rows]


def _get_one_or_raise(
    conn: sqlite3.Connection,
    sql: str,
    params: tuple[Any, ...],
    error_message: str,
) -> sqlite3.Row:
    row = conn.execute(sql, params).fetchone()
    if row is None:
        raise LibraryError(error_message)
    return row


def _promote_or_release_copy(
    conn: sqlite3.Connection,
    book_id: int,
    copy_id: int,
    now_str: str,
) -> int | None:
    """Promote the next PENDING reservation to READY_FOR_PICKUP, or release copy to AVAILABLE."""
    next_res = conn.execute(
        """
        SELECT reservation_id
        FROM reservations
        WHERE book_id = ? AND status = 'PENDING'
        ORDER BY queue_position ASC, reserved_at ASC, reservation_id ASC
        LIMIT 1
        """,
        (book_id,),
    ).fetchone()

    if next_res is not None:
        res_id = int(next_res["reservation_id"])
        conn.execute(
            """
            UPDATE reservations
            SET status = 'READY_FOR_PICKUP',
                fulfilled_copy_id = ?,
                notified_at = ?,
                expires_at = datetime(?, '+3 days')
            WHERE reservation_id = ?
            """,
            (copy_id, now_str, now_str, res_id),
        )
        conn.execute(
            "UPDATE book_copies SET availability_status = 'RESERVED' WHERE copy_id = ?",
            (copy_id,),
        )
        return res_id

    conn.execute(
        "UPDATE book_copies SET availability_status = 'AVAILABLE' WHERE copy_id = ?",
        (copy_id,),
    )
    return None


# ----------------------------------------------------------------------------
# Catalog Management
# ----------------------------------------------------------------------------

def add_publisher(
    conn: sqlite3.Connection,
    name: str,
    country: str | None = None,
    website: str | None = None,
    contact_email: str | None = None,
    established_year: int | None = None,
) -> dict[str, Any]:
    """Create a new publisher record."""
    try:
        with transaction(conn):
            cur = conn.execute(
                """
                INSERT INTO publishers (name, country, website, contact_email, established_year)
                VALUES (?, ?, ?, ?, ?)
                """,
                (name, country, website, contact_email, established_year),
            )
            row = conn.execute(
                "SELECT * FROM publishers WHERE publisher_id = ?", (cur.lastrowid,)
            ).fetchone()
            return dict(row)
    except sqlite3.IntegrityError as exc:
        raise LibraryError(f"Could not add publisher '{name}': {exc}") from exc


def add_category(
    conn: sqlite3.Connection,
    name: str,
    dewey_code: str | None = None,
    parent_category_id: int | None = None,
    description: str | None = None,
) -> dict[str, Any]:
    """Create a new book category (supports hierarchical parent categories)."""
    try:
        with transaction(conn):
            cur = conn.execute(
                """
                INSERT INTO categories (name, dewey_code, parent_category_id, description)
                VALUES (?, ?, ?, ?)
                """,
                (name, dewey_code, parent_category_id, description),
            )
            row = conn.execute(
                "SELECT * FROM categories WHERE category_id = ?", (cur.lastrowid,)
            ).fetchone()
            return dict(row)
    except sqlite3.IntegrityError as exc:
        raise LibraryError(f"Could not add category '{name}': {exc}") from exc


def add_author(
    conn: sqlite3.Connection,
    full_name: str,
    nationality: str | None = None,
    birth_year: int | None = None,
    biography: str | None = None,
) -> dict[str, Any]:
    """Create a new author record."""
    try:
        with transaction(conn):
            cur = conn.execute(
                """
                INSERT INTO authors (full_name, nationality, birth_year, biography)
                VALUES (?, ?, ?, ?)
                """,
                (full_name, nationality, birth_year, biography),
            )
            row = conn.execute(
                "SELECT * FROM authors WHERE author_id = ?", (cur.lastrowid,)
            ).fetchone()
            return dict(row)
    except sqlite3.IntegrityError as exc:
        raise LibraryError(f"Could not add author '{full_name}': {exc}") from exc


def add_book(
    conn: sqlite3.Connection,
    *,
    isbn: str,
    title: str,
    publisher_id: int,
    publication_year: int,
    author_ids: list[int],
    category_ids: list[int],
    subtitle: str | None = None,
    edition: str = "1st",
    language: str = "English",
    page_count: int | None = None,
    resource_format: str = "PHYSICAL",
    summary: str | None = None,
) -> dict[str, Any]:
    """Create a bibliographic book record linked to authors and categories."""
    if not author_ids:
        raise LibraryError("A book must have at least one author.")
    if not category_ids:
        raise LibraryError("A book must belong to at least one category.")

    try:
        with transaction(conn):
            cur = conn.execute(
                """
                INSERT INTO books (
                    isbn, title, subtitle, publisher_id, publication_year,
                    edition, language, page_count, resource_format, summary
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    isbn,
                    title,
                    subtitle,
                    publisher_id,
                    publication_year,
                    edition,
                    language,
                    page_count,
                    resource_format,
                    summary,
                ),
            )
            book_id = int(cur.lastrowid)

            for idx, author_id in enumerate(author_ids, start=1):
                role = "PRIMARY_AUTHOR" if idx == 1 else "CO_AUTHOR"
                conn.execute(
                    """
                    INSERT INTO book_authors (book_id, author_id, author_role, author_order)
                    VALUES (?, ?, ?, ?)
                    """,
                    (book_id, author_id, role, idx),
                )

            for idx, category_id in enumerate(category_ids):
                is_primary = 1 if idx == 0 else 0
                conn.execute(
                    """
                    INSERT INTO book_categories (book_id, category_id, is_primary)
                    VALUES (?, ?, ?)
                    """,
                    (book_id, category_id, is_primary),
                )

            row = conn.execute(
                "SELECT * FROM v_resource_availability WHERE book_id = ?", (book_id,)
            ).fetchone()
            return dict(row)
    except sqlite3.IntegrityError as exc:
        raise LibraryError(f"Could not add book '{title}': {exc}") from exc


def add_book_copy(
    conn: sqlite3.Connection,
    *,
    book_id: int,
    accession_number: str,
    barcode: str,
    shelf_location: str,
    condition_status: str = "NEW",
    is_reference_only: bool = False,
) -> dict[str, Any]:
    """Register a physical or digital copy unit for an existing book."""
    try:
        with transaction(conn):
            cur = conn.execute(
                """
                INSERT INTO book_copies (
                    book_id, accession_number, barcode, shelf_location,
                    condition_status, availability_status, is_reference_only
                )
                VALUES (?, ?, ?, ?, ?, 'AVAILABLE', ?)
                """,
                (
                    book_id,
                    accession_number,
                    barcode,
                    shelf_location,
                    condition_status,
                    1 if is_reference_only else 0,
                ),
            )
            row = conn.execute(
                "SELECT * FROM book_copies WHERE copy_id = ?", (cur.lastrowid,)
            ).fetchone()
            return dict(row)
    except sqlite3.IntegrityError as exc:
        raise LibraryError(f"Could not add book copy '{accession_number}': {exc}") from exc


def search_catalog(
    conn: sqlite3.Connection,
    *,
    query: str | None = None,
    category: str | None = None,
    resource_format: str | None = None,
    available_only: bool = False,
) -> list[dict[str, Any]]:
    """Search books and real-time availability using v_resource_availability."""
    clauses: list[str] = []
    params: list[Any] = []

    if query:
        like_q = f"%{query.strip()}%"
        clauses.append("(title LIKE ? OR isbn LIKE ? OR authors LIKE ? OR publisher_name LIKE ?)")
        params.extend([like_q, like_q, like_q, like_q])
    if category:
        clauses.append("primary_category LIKE ?")
        params.append(f"%{category.strip()}%")
    if resource_format:
        clauses.append("resource_format = ?")
        params.append(resource_format.strip().upper())
    if available_only:
        clauses.append("circulatable_available_copies > 0")

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    rows = conn.execute(
        f"""
        SELECT *
        FROM v_resource_availability
        {where_sql}
        ORDER BY title ASC
        """,
        tuple(params),
    ).fetchall()
    return _rows_to_dicts(rows)


def get_book_copies(conn: sqlite3.Connection, book_id: int) -> list[dict[str, Any]]:
    """List all inventory copies for a book."""
    rows = conn.execute(
        """
        SELECT cp.*, b.title, b.isbn
        FROM book_copies cp
        JOIN books b ON b.book_id = cp.book_id
        WHERE cp.book_id = ?
        ORDER BY cp.copy_id ASC
        """,
        (book_id,),
    ).fetchall()
    return _rows_to_dicts(rows)


# ----------------------------------------------------------------------------
# Member Management
# ----------------------------------------------------------------------------

def register_member(
    conn: sqlite3.Connection,
    *,
    card_number: str,
    full_name: str,
    email: str,
    tier_name: str = "STUDENT",
    phone: str | None = None,
    address: str | None = None,
    validity_days: int = 365,
) -> dict[str, Any]:
    """Register a new library member under an existing membership tier."""
    tier = _get_one_or_raise(
        conn,
        "SELECT tier_id FROM membership_tiers WHERE UPPER(tier_name) = UPPER(?)",
        (tier_name,),
        f"Unknown membership tier '{tier_name}'.",
    )
    joined = date.today()
    expiry = joined + timedelta(days=validity_days)

    try:
        with transaction(conn):
            cur = conn.execute(
                """
                INSERT INTO members (
                    card_number, full_name, email, phone, address,
                    tier_id, joined_date, expiry_date, status
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'ACTIVE')
                """,
                (
                    card_number,
                    full_name,
                    email,
                    phone,
                    address,
                    int(tier["tier_id"]),
                    joined.isoformat(),
                    expiry.isoformat(),
                ),
            )
            row = conn.execute(
                "SELECT * FROM v_member_financial_summary WHERE member_id = ?",
                (cur.lastrowid,),
            ).fetchone()
            return dict(row)
    except sqlite3.IntegrityError as exc:
        raise LibraryError(f"Could not register member '{card_number}': {exc}") from exc


def update_member_status(
    conn: sqlite3.Connection, member_id: int, status: str
) -> dict[str, Any]:
    """Update a member's account status (ACTIVE, SUSPENDED, EXPIRED)."""
    normalized = status.strip().upper()
    if normalized not in ("ACTIVE", "SUSPENDED", "EXPIRED"):
        raise LibraryError(f"Invalid member status '{status}'.")
    with transaction(conn):
        cur = conn.execute(
            "UPDATE members SET status = ? WHERE member_id = ?",
            (normalized, member_id),
        )
        if cur.rowcount == 0:
            raise LibraryError(f"Member {member_id} not found.")
    return get_member_summary(conn, member_id=member_id)


def get_member_summary(
    conn: sqlite3.Connection,
    *,
    member_id: int | None = None,
    card_number: str | None = None,
) -> dict[str, Any]:
    """Retrieve member profile, loan counts, and fine summary."""
    if member_id is not None:
        row = _get_one_or_raise(
            conn,
            "SELECT * FROM v_member_financial_summary WHERE member_id = ?",
            (member_id,),
            f"Member {member_id} not found.",
        )
        return dict(row)
    if card_number is not None:
        row = _get_one_or_raise(
            conn,
            "SELECT * FROM v_member_financial_summary WHERE card_number = ?",
            (card_number,),
            f"Member with card '{card_number}' not found.",
        )
        return dict(row)
    raise LibraryError("Provide either member_id or card_number.")


# ----------------------------------------------------------------------------
# Circulation: Issue, Renew, Return, Reserve
# ----------------------------------------------------------------------------

def issue_book(
    conn: sqlite3.Connection,
    *,
    member_id: int,
    copy_id: int | None = None,
    book_id: int | None = None,
    issued_by: str = "LIBRARIAN",
    issue_date: str | None = None,
) -> dict[str, Any]:
    """Issue a specific copy (or first available/held copy of a book) to a member."""
    if copy_id is None and book_id is None:
        raise LibraryError("Specify either copy_id or book_id to issue a book.")

    member = _get_one_or_raise(
        conn,
        """
        SELECT m.member_id, mt.loan_period_days
        FROM members m
        JOIN membership_tiers mt ON mt.tier_id = m.tier_id
        WHERE m.member_id = ?
        """,
        (member_id,),
        f"Member {member_id} not found.",
    )

    if issue_date is None:
        issued_dt = datetime.now()
    elif len(issue_date) == 10:
        issued_dt = datetime.fromisoformat(f"{issue_date} 09:00:00")
    else:
        issued_dt = datetime.fromisoformat(issue_date)

    issued_at_str = issued_dt.strftime("%Y-%m-%d %H:%M:%S")
    due_date_str = (issued_dt.date() + timedelta(days=int(member["loan_period_days"]))).isoformat()

    try:
        with transaction(conn):
            resolved_copy_id = copy_id
            if resolved_copy_id is None:
                # Verify book exists first
                _get_one_or_raise(
                    conn,
                    "SELECT book_id FROM books WHERE book_id = ?",
                    (book_id,),
                    f"Book {book_id} not found.",
                )
                # Prefer a copy already held for this member's READY_FOR_PICKUP reservation
                held = conn.execute(
                    """
                    SELECT fulfilled_copy_id
                    FROM reservations
                    WHERE book_id = ? AND member_id = ? AND status = 'READY_FOR_PICKUP'
                    LIMIT 1
                    """,
                    (book_id, member_id),
                ).fetchone()
                if held is not None and held["fulfilled_copy_id"] is not None:
                    resolved_copy_id = int(held["fulfilled_copy_id"])
                else:
                    avail = conn.execute(
                        """
                        SELECT copy_id
                        FROM book_copies
                        WHERE book_id = ?
                          AND availability_status = 'AVAILABLE'
                          AND is_reference_only = 0
                          AND condition_status != 'WITHDRAWN'
                        ORDER BY copy_id ASC
                        LIMIT 1
                        """,
                        (book_id,),
                    ).fetchone()
                    if avail is None:
                        raise LibraryError(
                            f"No circulatable copies currently available for book_id={book_id}."
                        )
                    resolved_copy_id = int(avail["copy_id"])

            cur = conn.execute(
                """
                INSERT INTO loans (copy_id, member_id, issued_at, due_date, status, issued_by)
                VALUES (?, ?, ?, ?, 'ACTIVE', ?)
                """,
                (resolved_copy_id, member_id, issued_at_str, due_date_str, issued_by),
            )
            row = conn.execute(
                "SELECT * FROM v_member_borrowing_history WHERE loan_id = ?",
                (cur.lastrowid,),
            ).fetchone()
            return dict(row)
    except (sqlite3.IntegrityError, sqlite3.OperationalError) as exc:
        raise LibraryError(str(exc)) from exc


def renew_loan(
    conn: sqlite3.Connection,
    loan_id: int,
    *,
    as_of_date: str | None = None,
) -> dict[str, Any]:
    """Extend an active loan's due date by one tier loan period if eligible."""
    loan = _get_one_or_raise(
        conn,
        """
        SELECT l.*, mt.loan_period_days
        FROM loans l
        JOIN members m ON m.member_id = l.member_id
        JOIN membership_tiers mt ON mt.tier_id = m.tier_id
        WHERE l.loan_id = ?
        """,
        (loan_id,),
        f"Loan {loan_id} not found.",
    )
    if loan["returned_at"] is not None:
        raise LibraryError(f"Loan {loan_id} has already been returned.")

    check_date = date.fromisoformat(as_of_date) if as_of_date else date.today()
    current_due = date.fromisoformat(loan["due_date"])
    if check_date > current_due or loan["status"] == "OVERDUE":
        raise LibraryError("Overdue loans cannot be renewed.")

    new_due = (current_due + timedelta(days=int(loan["loan_period_days"]))).isoformat()
    try:
        with transaction(conn):
            conn.execute(
                """
                UPDATE loans
                SET due_date = ?, renewal_count = renewal_count + 1
                WHERE loan_id = ?
                """,
                (new_due, loan_id),
            )
            row = conn.execute(
                "SELECT * FROM v_member_borrowing_history WHERE loan_id = ?",
                (loan_id,),
            ).fetchone()
            return dict(row)
    except (sqlite3.IntegrityError, sqlite3.OperationalError) as exc:
        raise LibraryError(str(exc)) from exc


def return_book(
    conn: sqlite3.Connection,
    loan_id: int,
    *,
    return_condition: str = "GOOD",
    returned_at: str | None = None,
    damage_or_lost_fine: float = 0.0,
    notes: str | None = None,
) -> dict[str, Any]:
    """Process a book return, trigger reservation promotion, and assess applicable fines."""
    normalized_cond = return_condition.strip().upper()
    if normalized_cond not in ("NEW", "GOOD", "FAIR", "DAMAGED", "LOST"):
        raise LibraryError(f"Invalid return_condition '{return_condition}'.")

    loan = _get_one_or_raise(
        conn,
        """
        SELECT l.*, cp.book_id
        FROM loans l
        JOIN book_copies cp ON cp.copy_id = l.copy_id
        WHERE l.loan_id = ?
        """,
        (loan_id,),
        f"Loan {loan_id} not found.",
    )
    if loan["returned_at"] is not None:
        raise LibraryError(f"Loan {loan_id} was already returned on {loan['returned_at']}.")

    if returned_at is None:
        ret_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    elif len(returned_at) == 10:
        ret_str = f"{returned_at} 12:00:00"
    else:
        ret_str = returned_at

    final_status = "LOST" if normalized_cond == "LOST" else "RETURNED"

    try:
        with transaction(conn):
            conn.execute(
                """
                UPDATE loans
                SET returned_at = ?,
                    status = ?,
                    return_condition = ?,
                    notes = COALESCE(?, notes)
                WHERE loan_id = ?
                """,
                (ret_str, final_status, normalized_cond, notes, loan_id),
            )

            if normalized_cond in ("DAMAGED", "LOST") and damage_or_lost_fine > 0:
                conn.execute(
                    """
                    INSERT INTO fines (
                        loan_id, member_id, fine_reason, days_overdue,
                        daily_rate_applied, amount, amount_paid, status, assessed_at
                    )
                    VALUES (?, ?, ?, 0, 0.0, ?, 0.0, 'UNPAID', ?)
                    """,
                    (
                        loan_id,
                        int(loan["member_id"]),
                        normalized_cond,
                        round(damage_or_lost_fine, 2),
                        ret_str,
                    ),
                )

            loan_row = conn.execute(
                "SELECT * FROM v_member_borrowing_history WHERE loan_id = ?",
                (loan_id,),
            ).fetchone()
            fines = _rows_to_dicts(
                conn.execute("SELECT * FROM fines WHERE loan_id = ?", (loan_id,)).fetchall()
            )
            held_res = conn.execute(
                """
                SELECT reservation_id, member_id, expires_at
                FROM reservations
                WHERE fulfilled_copy_id = ? AND status = 'READY_FOR_PICKUP'
                LIMIT 1
                """,
                (loan["copy_id"],),
            ).fetchone()

            return {
                "loan": dict(loan_row),
                "fines_assessed": fines,
                "promoted_reservation": dict(held_res) if held_res else None,
            }
    except (sqlite3.IntegrityError, sqlite3.OperationalError) as exc:
        raise LibraryError(str(exc)) from exc


def place_reservation(
    conn: sqlite3.Connection,
    *,
    book_id: int,
    member_id: int,
) -> dict[str, Any]:
    """Place a FIFO waitlist reservation for a book with no available circulatable copies."""
    avail = _get_one_or_raise(
        conn,
        "SELECT * FROM v_resource_availability WHERE book_id = ?",
        (book_id,),
        f"Book {book_id} not found.",
    )
    if int(avail["circulatable_available_copies"]) > 0:
        raise LibraryError(
            f"Book '{avail['title']}' has {avail['circulatable_available_copies']} available copy(ies); issue directly instead of reserving."
        )

    member = _get_one_or_raise(
        conn,
        """
        SELECT m.*, mt.max_reservations
        FROM members m
        JOIN membership_tiers mt ON mt.tier_id = m.tier_id
        WHERE m.member_id = ?
        """,
        (member_id,),
        f"Member {member_id} not found.",
    )
    if member["status"] != "ACTIVE":
        raise LibraryError("Only ACTIVE members can place reservations.")
    if member["expiry_date"] < date.today().isoformat():
        raise LibraryError("Member card has expired.")

    already_borrowing = conn.execute(
        """
        SELECT 1
        FROM loans l
        JOIN book_copies cp ON cp.copy_id = l.copy_id
        WHERE l.member_id = ? AND cp.book_id = ? AND l.returned_at IS NULL
        """,
        (member_id, book_id),
    ).fetchone()
    if already_borrowing is not None:
        raise LibraryError("Member already has an active loan for a copy of this book.")

    active_res_count = conn.execute(
        """
        SELECT COUNT(*) AS cnt
        FROM reservations
        WHERE member_id = ? AND status IN ('PENDING', 'READY_FOR_PICKUP')
        """,
        (member_id,),
    ).fetchone()["cnt"]
    if active_res_count >= int(member["max_reservations"]):
        raise LibraryError("Member has reached maximum concurrent reservations for their tier.")

    try:
        with transaction(conn):
            max_pos = conn.execute(
                """
                SELECT COALESCE(MAX(queue_position), 0) AS max_pos
                FROM reservations
                WHERE book_id = ? AND status IN ('PENDING', 'READY_FOR_PICKUP')
                """,
                (book_id,),
            ).fetchone()["max_pos"]
            next_pos = int(max_pos) + 1
            cur = conn.execute(
                """
                INSERT INTO reservations (book_id, member_id, queue_position, status)
                VALUES (?, ?, ?, 'PENDING')
                """,
                (book_id, member_id, next_pos),
            )
            conn.execute(
                """
                INSERT INTO circulation_audit_log (event_type, entity_type, entity_id, member_id, details)
                VALUES ('RESERVATION_PLACED', 'RESERVATION', ?, ?, ?)
                """,
                (cur.lastrowid, member_id, f"book_id={book_id}, queue_position={next_pos}"),
            )
            row = conn.execute(
                "SELECT * FROM v_active_reservation_queue WHERE reservation_id = ?",
                (cur.lastrowid,),
            ).fetchone()
            return dict(row)
    except sqlite3.IntegrityError as exc:
        raise LibraryError(f"Could not place reservation: {exc}") from exc


def cancel_reservation(conn: sqlite3.Connection, reservation_id: int) -> dict[str, Any]:
    """Cancel a reservation and promote the next waiter or release any held copy."""
    res = _get_one_or_raise(
        conn,
        "SELECT * FROM reservations WHERE reservation_id = ?",
        (reservation_id,),
        f"Reservation {reservation_id} not found.",
    )
    if res["status"] not in ("PENDING", "READY_FOR_PICKUP"):
        raise LibraryError(f"Reservation {reservation_id} is already {res['status']}.")

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with transaction(conn):
        conn.execute(
            "UPDATE reservations SET status = 'CANCELLED' WHERE reservation_id = ?",
            (reservation_id,),
        )
        promoted_id = None
        if res["status"] == "READY_FOR_PICKUP" and res["fulfilled_copy_id"] is not None:
            promoted_id = _promote_or_release_copy(
                conn, int(res["book_id"]), int(res["fulfilled_copy_id"]), now_str
            )

        conn.execute(
            """
            INSERT INTO circulation_audit_log (event_type, entity_type, entity_id, member_id, details)
            VALUES ('RESERVATION_CANCELLED', 'RESERVATION', ?, ?, ?)
            """,
            (reservation_id, res["member_id"], f"book_id={res['book_id']}, promoted={promoted_id}"),
        )
    return {"reservation_id": reservation_id, "status": "CANCELLED", "promoted_reservation_id": promoted_id}


def expire_stale_holds(
    conn: sqlite3.Connection, *, as_of: str | None = None
) -> list[dict[str, Any]]:
    """Expire READY_FOR_PICKUP holds past expires_at and pass the copy to the next waiter."""
    now_str = as_of or datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    expired = conn.execute(
        """
        SELECT reservation_id, book_id, member_id, fulfilled_copy_id
        FROM reservations
        WHERE status = 'READY_FOR_PICKUP' AND expires_at IS NOT NULL AND expires_at < ?
        """,
        (now_str,),
    ).fetchall()

    results: list[dict[str, Any]] = []
    if not expired:
        return results

    with transaction(conn):
        for row in expired:
            res_id = int(row["reservation_id"])
            conn.execute(
                "UPDATE reservations SET status = 'EXPIRED' WHERE reservation_id = ?",
                (res_id,),
            )
            promoted_id = None
            if row["fulfilled_copy_id"] is not None:
                promoted_id = _promote_or_release_copy(
                    conn, int(row["book_id"]), int(row["fulfilled_copy_id"]), now_str
                )
            conn.execute(
                """
                INSERT INTO circulation_audit_log (event_type, entity_type, entity_id, member_id, details)
                VALUES ('RESERVATION_EXPIRED', 'RESERVATION', ?, ?, ?)
                """,
                (res_id, row["member_id"], f"book_id={row['book_id']}, promoted={promoted_id}"),
            )
            results.append(
                {
                    "expired_reservation_id": res_id,
                    "book_id": int(row["book_id"]),
                    "promoted_reservation_id": promoted_id,
                }
            )
    return results


# ----------------------------------------------------------------------------
# Overdue Tracking, Fines, History, and Utilization Reports
# ----------------------------------------------------------------------------

def identify_overdue_books(
    conn: sqlite3.Connection, *, as_of_date: str | None = None
) -> list[dict[str, Any]]:
    """Identify all unreturned loans past their due date as of today or as_of_date."""
    if as_of_date is None:
        rows = conn.execute("SELECT * FROM v_overdue_loans").fetchall()
        return _rows_to_dicts(rows)

    rows = conn.execute(
        """
        SELECT
            l.loan_id,
            m.member_id,
            m.card_number,
            m.full_name AS member_name,
            m.email AS member_email,
            m.phone AS member_phone,
            mt.tier_name,
            b.book_id,
            b.isbn,
            b.title AS book_title,
            cp.copy_id,
            cp.accession_number,
            l.issued_at,
            l.due_date,
            CAST(julianday(?) - julianday(l.due_date) AS INTEGER) AS days_overdue,
            mt.daily_fine_rate,
            ROUND(
                MAX(0, CAST(julianday(?) - julianday(l.due_date) AS INTEGER)) * mt.daily_fine_rate,
                2
            ) AS accrued_fine_estimate,
            l.renewal_count
        FROM loans l
        JOIN members m ON m.member_id = l.member_id
        JOIN membership_tiers mt ON mt.tier_id = m.tier_id
        JOIN book_copies cp ON cp.copy_id = l.copy_id
        JOIN books b ON b.book_id = cp.book_id
        WHERE l.returned_at IS NULL
          AND ? > l.due_date
        ORDER BY days_overdue DESC, l.due_date ASC
        """,
        (as_of_date, as_of_date, as_of_date),
    ).fetchall()
    return _rows_to_dicts(rows)


def list_fines(
    conn: sqlite3.Connection,
    *,
    member_id: int | None = None,
    unpaid_only: bool = False,
) -> list[dict[str, Any]]:
    """List assessed fines, optionally filtered by member or unpaid status."""
    clauses: list[str] = []
    params: list[Any] = []
    if member_id is not None:
        clauses.append("f.member_id = ?")
        params.append(member_id)
    if unpaid_only:
        clauses.append("f.status IN ('UNPAID', 'PARTIAL')")

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    rows = conn.execute(
        f"""
        SELECT
            f.*,
            m.card_number,
            m.full_name AS member_name,
            b.title AS book_title,
            ROUND(f.amount - f.amount_paid, 2) AS balance_due
        FROM fines f
        JOIN members m ON m.member_id = f.member_id
        JOIN loans l ON l.loan_id = f.loan_id
        JOIN book_copies cp ON cp.copy_id = l.copy_id
        JOIN books b ON b.book_id = cp.book_id
        {where_sql}
        ORDER BY f.assessed_at DESC, f.fine_id DESC
        """,
        tuple(params),
    ).fetchall()
    return _rows_to_dicts(rows)


def pay_fine(
    conn: sqlite3.Connection,
    fine_id: int,
    amount: float,
    *,
    payment_method: str = "CARD",
) -> dict[str, Any]:
    """Record a full or partial payment against an existing fine."""
    method = payment_method.strip().upper()
    if method not in ("CASH", "CARD", "ONLINE"):
        raise LibraryError(f"Invalid payment method '{payment_method}'.")
    if amount <= 0:
        raise LibraryError("Payment amount must be positive.")

    fine = _get_one_or_raise(
        conn,
        "SELECT * FROM fines WHERE fine_id = ?",
        (fine_id,),
        f"Fine {fine_id} not found.",
    )
    if fine["status"] in ("PAID", "WAIVED"):
        raise LibraryError(f"Fine {fine_id} is already {fine['status']}.")

    remaining = round(float(fine["amount"]) - float(fine["amount_paid"]), 2)
    if round(amount, 2) > remaining:
        raise LibraryError(
            f"Payment ${amount:.2f} exceeds remaining balance ${remaining:.2f}."
        )

    new_paid = round(float(fine["amount_paid"]) + amount, 2)
    new_status = "PAID" if new_paid >= float(fine["amount"]) else "PARTIAL"
    paid_at_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    with transaction(conn):
        conn.execute(
            """
            UPDATE fines
            SET amount_paid = ?,
                status = ?,
                paid_at = ?,
                payment_method = ?
            WHERE fine_id = ?
            """,
            (new_paid, new_status, paid_at_str, method, fine_id),
        )
        row = conn.execute("SELECT * FROM fines WHERE fine_id = ?", (fine_id,)).fetchone()
        return dict(row)


def waive_fine(
    conn: sqlite3.Connection, fine_id: int, reason: str
) -> dict[str, Any]:
    """Waive an unpaid or partially paid fine with an administrative reason."""
    fine = _get_one_or_raise(
        conn,
        "SELECT * FROM fines WHERE fine_id = ?",
        (fine_id,),
        f"Fine {fine_id} not found.",
    )
    if fine["status"] in ("PAID", "WAIVED"):
        raise LibraryError(f"Fine {fine_id} is already {fine['status']}.")

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with transaction(conn):
        conn.execute(
            """
            UPDATE fines
            SET status = 'WAIVED',
                payment_method = 'WAIVER',
                paid_at = ?,
                waived_reason = ?
            WHERE fine_id = ?
            """,
            (now_str, reason, fine_id),
        )
        row = conn.execute("SELECT * FROM fines WHERE fine_id = ?", (fine_id,)).fetchone()
        return dict(row)


def get_borrowing_history(
    conn: sqlite3.Connection,
    *,
    member_id: int | None = None,
    book_id: int | None = None,
    limit: int = 50,
) -> list[dict[str, Any]]:
    """Retrieve chronological borrowing history filtered optionally by member or book."""
    clauses: list[str] = []
    params: list[Any] = []
    if member_id is not None:
        clauses.append("member_id = ?")
        params.append(member_id)
    if book_id is not None:
        clauses.append("book_id = ?")
        params.append(book_id)

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    params.append(limit)
    rows = conn.execute(
        f"""
        SELECT *
        FROM v_member_borrowing_history
        {where_sql}
        ORDER BY issued_at DESC, loan_id DESC
        LIMIT ?
        """,
        tuple(params),
    ).fetchall()
    return _rows_to_dicts(rows)


def generate_utilization_report(conn: sqlite3.Connection) -> dict[str, Any]:
    """Compile a comprehensive library utilization, circulation, overdue, and financial report."""
    overview = dict(
        conn.execute(
            """
            SELECT
                (SELECT COUNT(*) FROM books) AS total_titles,
                (SELECT COUNT(*) FROM book_copies) AS total_copies,
                (SELECT COUNT(*) FROM book_copies WHERE availability_status = 'AVAILABLE' AND is_reference_only = 0) AS available_circulatable_copies,
                (SELECT COUNT(*) FROM book_copies WHERE availability_status = 'ISSUED') AS currently_issued_copies,
                (SELECT COUNT(*) FROM book_copies WHERE availability_status = 'RESERVED') AS currently_reserved_copies,
                (SELECT COUNT(*) FROM members WHERE status = 'ACTIVE') AS active_members,
                (SELECT COUNT(*) FROM loans) AS total_lifetime_loans,
                (SELECT COUNT(*) FROM loans WHERE returned_at IS NULL) AS active_loans,
                (SELECT COUNT(*) FROM v_overdue_loans) AS overdue_loans,
                (SELECT COUNT(*) FROM reservations WHERE status IN ('PENDING', 'READY_FOR_PICKUP')) AS active_reservations,
                ROUND(COALESCE((SELECT SUM(amount) FROM fines), 0.0), 2) AS total_fines_assessed,
                ROUND(COALESCE((SELECT SUM(amount_paid) FROM fines), 0.0), 2) AS total_fines_collected,
                ROUND(COALESCE((SELECT SUM(amount - amount_paid) FROM fines WHERE status IN ('UNPAID', 'PARTIAL')), 0.0), 2) AS total_fines_outstanding
            """
        ).fetchone()
    )

    by_category = _rows_to_dicts(
        conn.execute(
            """
            SELECT *
            FROM v_library_utilization_summary
            ORDER BY total_loans DESC, turnover_rate_per_copy DESC, category_name ASC
            """
        ).fetchall()
    )

    by_format = _rows_to_dicts(
        conn.execute(
            """
            SELECT
                b.resource_format,
                COUNT(DISTINCT b.book_id) AS titles,
                COUNT(DISTINCT cp.copy_id) AS copies,
                COUNT(DISTINCT l.loan_id) AS total_loans,
                COUNT(DISTINCT CASE WHEN l.returned_at IS NULL THEN l.loan_id END) AS active_loans
            FROM books b
            LEFT JOIN book_copies cp ON cp.book_id = b.book_id
            LEFT JOIN loans l ON l.copy_id = cp.copy_id
            GROUP BY b.resource_format
            ORDER BY total_loans DESC
            """
        ).fetchall()
    )

    top_books = _rows_to_dicts(
        conn.execute(
            """
            SELECT
                b.book_id,
                b.title,
                b.resource_format,
                COUNT(DISTINCT cp.copy_id) AS copy_count,
                COUNT(DISTINCT l.loan_id) AS total_borrows,
                COUNT(DISTINCT CASE WHEN r.status IN ('PENDING', 'READY_FOR_PICKUP') THEN r.reservation_id END) AS waitlist_count
            FROM books b
            LEFT JOIN book_copies cp ON cp.book_id = b.book_id
            LEFT JOIN loans l ON l.copy_id = cp.copy_id
            LEFT JOIN reservations r ON r.book_id = b.book_id
            GROUP BY b.book_id, b.title, b.resource_format
            ORDER BY total_borrows DESC, waitlist_count DESC, b.title ASC
            LIMIT 10
            """
        ).fetchall()
    )

    overdue_loans = identify_overdue_books(conn)
    reservation_queue = _rows_to_dicts(
        conn.execute("SELECT * FROM v_active_reservation_queue").fetchall()
    )

    return {
        "overview": overview,
        "by_category": by_category,
        "by_format": by_format,
        "top_books": top_books,
        "overdue_loans": overdue_loans,
        "reservation_queue": reservation_queue,
    }

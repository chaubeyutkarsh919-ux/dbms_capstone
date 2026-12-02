# Architecture, ER Model, and Normalization Analysis

## 1. System Overview

The **Digital Library and Resource Circulation Management System** separates **bibliographic records** (`books`) from **physical/digital inventory units** (`book_copies`), and separates **member records** (`members`) from **membership tier policies** (`membership_tiers`). This separation enables exact copy-level circulation tracking, FIFO title-level reservations, automatic overdue fine assessment, complete borrowing histories, and utilization analytics.

---

## 2. Entity-Relationship (ER) Diagram

```mermaid
erDiagram
    PUBLISHERS ||--o{ BOOKS : publishes
    BOOKS ||--o{ BOOK_COPIES : "has copies"
    BOOKS ||--o{ BOOK_AUTHORS : "written by"
    AUTHORS ||--o{ BOOK_AUTHORS : "authors"
    BOOKS ||--o{ BOOK_CATEGORIES : "classified under"
    CATEGORIES ||--o{ BOOK_CATEGORIES : "contains"
    CATEGORIES o|--o{ CATEGORIES : "parent category"

    MEMBERSHIP_TIERS ||--o{ MEMBERS : "governs policy"
    MEMBERS ||--o{ LOANS : borrows
    BOOK_COPIES ||--o{ LOANS : "circulated in"
    MEMBERS ||--o{ RESERVATIONS : places
    BOOKS ||--o{ RESERVATIONS : "waitlisted for"
    BOOK_COPIES |o--o{ RESERVATIONS : "held for pickup"

    LOANS ||--o{ FINES : "incurs"
    MEMBERS ||--o{ FINES : "owes"

    PUBLISHERS {
        int publisher_id PK
        text name UK
        text country
        text website
        text contact_email
        int established_year
    }

    AUTHORS {
        int author_id PK
        text full_name
        text nationality
        int birth_year
        text biography
    }

    CATEGORIES {
        int category_id PK
        text name UK
        text dewey_code UK
        int parent_category_id FK
        text description
    }

    BOOKS {
        int book_id PK
        text isbn UK
        text title
        text subtitle
        int publisher_id FK
        int publication_year
        text edition
        text language
        int page_count
        text resource_format
    }

    BOOK_COPIES {
        int copy_id PK
        int book_id FK
        text accession_number UK
        text barcode UK
        text shelf_location
        date acquisition_date
        text condition_status
        text availability_status
        int is_reference_only
    }

    MEMBERSHIP_TIERS {
        int tier_id PK
        text tier_name UK
        int max_concurrent_loans
        int loan_period_days
        int max_renewals
        int max_reservations
        real daily_fine_rate
        real max_unpaid_fine_limit
    }

    MEMBERS {
        int member_id PK
        text card_number UK
        text full_name
        text email UK
        text phone
        text address
        int tier_id FK
        date joined_date
        date expiry_date
        text status
    }

    LOANS {
        int loan_id PK
        int copy_id FK
        int member_id FK
        datetime issued_at
        date due_date
        datetime returned_at
        int renewal_count
        text status
        text issued_by
        text return_condition
    }

    RESERVATIONS {
        int reservation_id PK
        int book_id FK
        int member_id FK
        datetime reserved_at
        datetime expires_at
        int queue_position
        text status
        int fulfilled_copy_id FK
        datetime notified_at
    }

    FINES {
        int fine_id PK
        int loan_id FK
        int member_id FK
        text fine_reason
        int days_overdue
        real daily_rate_applied
        real amount
        real amount_paid
        text status
        datetime assessed_at
        datetime paid_at
        text payment_method
    }
```

---

## 3. Normalization Analysis (1NF to BCNF)

Every relation in [01_schema.sql](file:///Users/utkarshchaubey/dbms_capstone/sql/01_schema.sql) satisfies **Boyce-Codd Normal Form (BCNF)** (and therefore 1NF, 2NF, and 3NF):

1. **First Normal Form (1NF) — Atomic Attributes & No Repeating Groups:**
   - Multi-valued attributes such as a book having multiple authors or multiple subjects are factored into junction tables (`book_authors` and `book_categories`) rather than comma-separated columns or `author_1, author_2` columns.
   - Multi-copy holdings are factored into `book_copies` rather than embedding copy arrays inside `books`.

2. **Second Normal Form (2NF) — No Partial Dependencies on Composite Keys:**
   - The only composite-key tables are `book_authors(book_id, author_id)` and `book_categories(book_id, category_id)`.
   - In `book_authors`, `author_role` and `author_order` depend on the full pair `(book_id, author_id)` (an author may be `PRIMARY_AUTHOR` on one book and `EDITOR` on another).
   - In `book_categories`, `is_primary` depends on the full pair `(book_id, category_id)`.
   - All other tables use a single-attribute surrogate primary key, eliminating partial dependencies by definition.

3. **Third Normal Form (3NF) — No Transitive Dependencies:**
   - `members` references `membership_tiers(tier_id)` instead of storing `(tier_name, max_concurrent_loans, loan_period_days, daily_fine_rate)` directly on every member row (`member_id -> tier_id -> policy attributes` is eliminated).
   - `books` references `publishers(publisher_id)` instead of storing `(publisher_name, publisher_country, publisher_website)` on each book.
   - `book_copies` stores copy-specific inventory state (`accession_number`, `barcode`, `shelf_location`, `condition_status`, `availability_status`), while bibliographic attributes (`title`, `isbn`, `publisher_id`, `publication_year`) remain exclusively in `books`.
   - Note on `fines.daily_rate_applied` and `fines.member_id`: `daily_rate_applied` is a **point-in-time historical snapshot** of the rate in effect when the fine was assessed (so future policy changes on `membership_tiers` do not retroactively alter historical fine amounts).

4. **Boyce-Codd Normal Form (BCNF) — Every Determinant is a Candidate Key:**
   - For every table, every non-trivial functional dependency $X \to Y$ has $X$ as a superkey (e.g., `isbn`, `card_number`, `email`, `accession_number`, `barcode`, `tier_name`, `dewey_code` are all declared `UNIQUE`).

---

## 4. Database-Level Invariants (Triggers & Partial Indexes)

Core circulation rules are enforced inside SQLite itself ([02_triggers_and_views.sql](file:///Users/utkarshchaubey/dbms_capstone/sql/02_triggers_and_views.sql)), not solely in application code:

- **One Active Loan per Copy:** Partial unique index `idx_loans_one_active_per_copy` (`WHERE returned_at IS NULL`) guarantees a physical copy cannot be checked out twice concurrently.
- **One Active Reservation per Member/Book:** Partial unique index `idx_reservations_one_active_per_member_book` prevents duplicate waitlist entries.
- **Checkout Eligibility (`trg_validate_loan_insert`):** Blocks issuing reference-only or withdrawn copies, unavailable copies (unless `RESERVED` specifically for the requesting member's `READY_FOR_PICKUP` hold), inactive/expired members, members at `max_concurrent_loans`, and members exceeding `max_unpaid_fine_limit`.
- **Automatic State Transitions (`trg_after_loan_insert`, `trg_after_loan_return`):** Automatically marks issued copies `ISSUED`, fulfills matching `READY_FOR_PICKUP` reservations, promotes the earliest `PENDING` reservation on return (with a 3-day pickup window), updates copy status (`AVAILABLE`, `RESERVED`, `MAINTENANCE`, or `LOST`), and calculates & records overdue fines.
- **Renewal Guard (`trg_validate_loan_renewal`):** Disallows renewing overdue loans, loans past `max_renewals`, or books with waiting patrons (`PENDING` reservations).
- **Immutable Audit Trail (`circulation_audit_log`):** Captures `BOOK_ISSUED`, `LOAN_RENEWED`, `BOOK_RETURNED`, `FINE_ASSESSED`, and `FINE_UPDATED` events via triggers.

---

## 5. Indexing & Concurrency Strategy

- **Hot Operational Indexes:** Partial index `idx_loans_due_date_active` (`WHERE returned_at IS NULL`) accelerates overdue scans; composite indexes `(book_id, status, queue_position)` on `reservations` and `(member_id, status)` on `loans` and `fines` speed up checkout validation and queue promotion.
- **Transaction Isolation:** All write workflows in [services.py](file:///Users/utkarshchaubey/dbms_capstone/src/library_db/services.py) run inside `BEGIN IMMEDIATE` transactions with `PRAGMA foreign_keys = ON` and `PRAGMA busy_timeout = 5000`, preventing race conditions when two librarians attempt to issue the last copy simultaneously.

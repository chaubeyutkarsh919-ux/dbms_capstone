-- ============================================================================
-- Digital Library and Resource Circulation Management System
-- File: sql/01_schema.sql
-- Dialect: SQLite 3 (Strict Foreign Keys, 3NF/BCNF Normalized Schema)
-- ============================================================================

PRAGMA foreign_keys = ON;

-- Drop tables in reverse dependency order if re-initializing cleanly
DROP TABLE IF EXISTS circulation_audit_log;
DROP TABLE IF EXISTS fines;
DROP TABLE IF EXISTS reservations;
DROP TABLE IF EXISTS loans;
DROP TABLE IF EXISTS book_categories;
DROP TABLE IF EXISTS book_authors;
DROP TABLE IF EXISTS book_copies;
DROP TABLE IF EXISTS books;
DROP TABLE IF EXISTS categories;
DROP TABLE IF EXISTS authors;
DROP TABLE IF EXISTS publishers;
DROP TABLE IF EXISTS members;
DROP TABLE IF EXISTS membership_tiers;

-- ----------------------------------------------------------------------------
-- 1. Membership Tiers (Eliminates transitive dependencies from members -> 3NF)
-- ----------------------------------------------------------------------------
CREATE TABLE membership_tiers (
    tier_id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    tier_name               TEXT    NOT NULL UNIQUE,
    max_concurrent_loans    INTEGER NOT NULL CHECK (max_concurrent_loans > 0),
    loan_period_days        INTEGER NOT NULL CHECK (loan_period_days > 0),
    max_renewals            INTEGER NOT NULL DEFAULT 2 CHECK (max_renewals >= 0),
    max_reservations        INTEGER NOT NULL DEFAULT 3 CHECK (max_reservations >= 0),
    daily_fine_rate         REAL    NOT NULL CHECK (daily_fine_rate >= 0.0),
    max_unpaid_fine_limit   REAL    NOT NULL DEFAULT 25.00 CHECK (max_unpaid_fine_limit >= 0.0),
    description             TEXT
);

-- ----------------------------------------------------------------------------
-- 2. Library Members
-- ----------------------------------------------------------------------------
CREATE TABLE members (
    member_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    card_number     TEXT    NOT NULL UNIQUE,
    full_name       TEXT    NOT NULL,
    email           TEXT    NOT NULL UNIQUE,
    phone           TEXT,
    address         TEXT,
    tier_id         INTEGER NOT NULL,
    joined_date     TEXT    NOT NULL DEFAULT (date('now')),
    expiry_date     TEXT    NOT NULL,
    status          TEXT    NOT NULL DEFAULT 'ACTIVE'
                    CHECK (status IN ('ACTIVE', 'SUSPENDED', 'EXPIRED')),
    created_at      TEXT    NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (tier_id) REFERENCES membership_tiers(tier_id) ON DELETE RESTRICT,
    CHECK (expiry_date >= joined_date)
);

-- ----------------------------------------------------------------------------
-- 3. Publishers
-- ----------------------------------------------------------------------------
CREATE TABLE publishers (
    publisher_id        INTEGER PRIMARY KEY AUTOINCREMENT,
    name                TEXT    NOT NULL UNIQUE,
    country             TEXT,
    website             TEXT,
    contact_email       TEXT,
    established_year    INTEGER CHECK (established_year IS NULL OR established_year BETWEEN 1400 AND 2100)
);

-- ----------------------------------------------------------------------------
-- 4. Authors
-- ----------------------------------------------------------------------------
CREATE TABLE authors (
    author_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name       TEXT    NOT NULL,
    nationality     TEXT,
    birth_year      INTEGER CHECK (birth_year IS NULL OR birth_year BETWEEN -1000 AND 2100),
    biography       TEXT
);

-- ----------------------------------------------------------------------------
-- 5. Categories (Hierarchical self-referencing taxonomy)
-- ----------------------------------------------------------------------------
CREATE TABLE categories (
    category_id         INTEGER PRIMARY KEY AUTOINCREMENT,
    name                TEXT    NOT NULL UNIQUE,
    dewey_code          TEXT    UNIQUE,
    parent_category_id  INTEGER,
    description         TEXT,
    FOREIGN KEY (parent_category_id) REFERENCES categories(category_id) ON DELETE SET NULL,
    CHECK (parent_category_id IS NULL OR parent_category_id != category_id)
);

-- ----------------------------------------------------------------------------
-- 6. Books (Bibliographic / Title-level metadata)
-- ----------------------------------------------------------------------------
CREATE TABLE books (
    book_id             INTEGER PRIMARY KEY AUTOINCREMENT,
    isbn                TEXT    NOT NULL UNIQUE,
    title               TEXT    NOT NULL,
    subtitle            TEXT,
    publisher_id        INTEGER NOT NULL,
    publication_year    INTEGER NOT NULL CHECK (publication_year BETWEEN 1450 AND 2100),
    edition             TEXT    NOT NULL DEFAULT '1st',
    language            TEXT    NOT NULL DEFAULT 'English',
    page_count          INTEGER CHECK (page_count IS NULL OR page_count > 0),
    resource_format     TEXT    NOT NULL DEFAULT 'PHYSICAL'
                        CHECK (resource_format IN ('PHYSICAL', 'EBOOK', 'AUDIOBOOK', 'REFERENCE')),
    summary             TEXT,
    created_at          TEXT    NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (publisher_id) REFERENCES publishers(publisher_id) ON DELETE RESTRICT
);

-- ----------------------------------------------------------------------------
-- 7. Book-Authors Junction (M:N with author role and ordering)
-- ----------------------------------------------------------------------------
CREATE TABLE book_authors (
    book_id         INTEGER NOT NULL,
    author_id       INTEGER NOT NULL,
    author_role     TEXT    NOT NULL DEFAULT 'PRIMARY_AUTHOR'
                    CHECK (author_role IN ('PRIMARY_AUTHOR', 'CO_AUTHOR', 'EDITOR', 'TRANSLATOR')),
    author_order    INTEGER NOT NULL DEFAULT 1 CHECK (author_order > 0),
    PRIMARY KEY (book_id, author_id),
    FOREIGN KEY (book_id)   REFERENCES books(book_id)     ON DELETE CASCADE,
    FOREIGN KEY (author_id) REFERENCES authors(author_id) ON DELETE RESTRICT
);

-- ----------------------------------------------------------------------------
-- 8. Book-Categories Junction (M:N with primary subject flag)
-- ----------------------------------------------------------------------------
CREATE TABLE book_categories (
    book_id     INTEGER NOT NULL,
    category_id INTEGER NOT NULL,
    is_primary  INTEGER NOT NULL DEFAULT 0 CHECK (is_primary IN (0, 1)),
    PRIMARY KEY (book_id, category_id),
    FOREIGN KEY (book_id)     REFERENCES books(book_id)         ON DELETE CASCADE,
    FOREIGN KEY (category_id) REFERENCES categories(category_id) ON DELETE RESTRICT
);

-- ----------------------------------------------------------------------------
-- 9. Book Copies (Individual circulatable / trackable inventory units)
-- ----------------------------------------------------------------------------
CREATE TABLE book_copies (
    copy_id             INTEGER PRIMARY KEY AUTOINCREMENT,
    book_id             INTEGER NOT NULL,
    accession_number    TEXT    NOT NULL UNIQUE,
    barcode             TEXT    NOT NULL UNIQUE,
    shelf_location      TEXT    NOT NULL,
    acquisition_date    TEXT    NOT NULL DEFAULT (date('now')),
    condition_status    TEXT    NOT NULL DEFAULT 'GOOD'
                        CHECK (condition_status IN ('NEW', 'GOOD', 'FAIR', 'DAMAGED', 'WITHDRAWN')),
    availability_status TEXT    NOT NULL DEFAULT 'AVAILABLE'
                        CHECK (availability_status IN ('AVAILABLE', 'ISSUED', 'RESERVED', 'MAINTENANCE', 'LOST')),
    is_reference_only   INTEGER NOT NULL DEFAULT 0 CHECK (is_reference_only IN (0, 1)),
    FOREIGN KEY (book_id) REFERENCES books(book_id) ON DELETE RESTRICT
);

-- ----------------------------------------------------------------------------
-- 10. Loans (Issues, Due Dates, Renewals, Returns, and Borrowing History)
-- ----------------------------------------------------------------------------
CREATE TABLE loans (
    loan_id             INTEGER PRIMARY KEY AUTOINCREMENT,
    copy_id             INTEGER NOT NULL,
    member_id           INTEGER NOT NULL,
    issued_at           TEXT    NOT NULL DEFAULT (datetime('now')),
    due_date            TEXT    NOT NULL,
    returned_at         TEXT,
    renewal_count       INTEGER NOT NULL DEFAULT 0 CHECK (renewal_count >= 0),
    status              TEXT    NOT NULL DEFAULT 'ACTIVE'
                        CHECK (status IN ('ACTIVE', 'RETURNED', 'OVERDUE', 'LOST')),
    issued_by           TEXT    NOT NULL DEFAULT 'SYSTEM',
    return_condition    TEXT    CHECK (return_condition IS NULL OR return_condition IN ('NEW', 'GOOD', 'FAIR', 'DAMAGED', 'LOST')),
    notes               TEXT,
    FOREIGN KEY (copy_id)   REFERENCES book_copies(copy_id) ON DELETE RESTRICT,
    FOREIGN KEY (member_id) REFERENCES members(member_id)   ON DELETE RESTRICT,
    CHECK (due_date >= date(issued_at)),
    CHECK (returned_at IS NULL OR returned_at >= issued_at)
);

-- ----------------------------------------------------------------------------
-- 11. Reservations (Waitlist & Hold Pickup Management)
-- ----------------------------------------------------------------------------
CREATE TABLE reservations (
    reservation_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    book_id             INTEGER NOT NULL,
    member_id           INTEGER NOT NULL,
    reserved_at         TEXT    NOT NULL DEFAULT (datetime('now')),
    expires_at          TEXT,
    queue_position      INTEGER NOT NULL CHECK (queue_position > 0),
    status              TEXT    NOT NULL DEFAULT 'PENDING'
                        CHECK (status IN ('PENDING', 'READY_FOR_PICKUP', 'FULFILLED', 'CANCELLED', 'EXPIRED')),
    fulfilled_copy_id   INTEGER,
    notified_at         TEXT,
    FOREIGN KEY (book_id)           REFERENCES books(book_id)       ON DELETE CASCADE,
    FOREIGN KEY (member_id)         REFERENCES members(member_id)   ON DELETE CASCADE,
    FOREIGN KEY (fulfilled_copy_id) REFERENCES book_copies(copy_id) ON DELETE SET NULL
);

-- ----------------------------------------------------------------------------
-- 12. Fines (Overdue, Damage, and Loss Penalties & Payments)
-- ----------------------------------------------------------------------------
CREATE TABLE fines (
    fine_id             INTEGER PRIMARY KEY AUTOINCREMENT,
    loan_id             INTEGER NOT NULL,
    member_id           INTEGER NOT NULL,
    fine_reason         TEXT    NOT NULL DEFAULT 'OVERDUE'
                        CHECK (fine_reason IN ('OVERDUE', 'DAMAGED', 'LOST')),
    days_overdue        INTEGER NOT NULL DEFAULT 0 CHECK (days_overdue >= 0),
    daily_rate_applied  REAL    NOT NULL DEFAULT 0.0 CHECK (daily_rate_applied >= 0.0),
    amount              REAL    NOT NULL CHECK (amount >= 0.0),
    amount_paid         REAL    NOT NULL DEFAULT 0.0 CHECK (amount_paid >= 0.0 AND amount_paid <= amount),
    status              TEXT    NOT NULL DEFAULT 'UNPAID'
                        CHECK (status IN ('UNPAID', 'PARTIAL', 'PAID', 'WAIVED')),
    assessed_at         TEXT    NOT NULL DEFAULT (datetime('now')),
    paid_at             TEXT,
    payment_method      TEXT    CHECK (payment_method IS NULL OR payment_method IN ('CASH', 'CARD', 'ONLINE', 'WAIVER')),
    waived_reason       TEXT,
    FOREIGN KEY (loan_id)   REFERENCES loans(loan_id)     ON DELETE RESTRICT,
    FOREIGN KEY (member_id) REFERENCES members(member_id) ON DELETE RESTRICT
);

-- ----------------------------------------------------------------------------
-- 13. Circulation Audit Log (Immutable event ledger populated by triggers)
-- ----------------------------------------------------------------------------
CREATE TABLE circulation_audit_log (
    log_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    event_type  TEXT    NOT NULL,
    entity_type TEXT    NOT NULL,
    entity_id   INTEGER NOT NULL,
    member_id   INTEGER,
    details     TEXT,
    created_at  TEXT    NOT NULL DEFAULT (datetime('now'))
);

-- ----------------------------------------------------------------------------
-- Performance Indexes
-- ----------------------------------------------------------------------------
CREATE INDEX idx_books_title              ON books(title);
CREATE INDEX idx_books_publisher          ON books(publisher_id);
CREATE INDEX idx_authors_name             ON authors(full_name);
CREATE INDEX idx_book_copies_book         ON book_copies(book_id);
CREATE INDEX idx_book_copies_status       ON book_copies(availability_status);
CREATE INDEX idx_members_tier             ON members(tier_id);
CREATE INDEX idx_members_status           ON members(status);
CREATE INDEX idx_loans_member_status      ON loans(member_id, status);
CREATE INDEX idx_loans_copy_status        ON loans(copy_id, status);
CREATE INDEX idx_loans_due_date_active    ON loans(due_date) WHERE returned_at IS NULL;
CREATE UNIQUE INDEX idx_loans_one_active_per_copy ON loans(copy_id) WHERE returned_at IS NULL;
CREATE INDEX idx_reservations_book_queue  ON reservations(book_id, status, queue_position);
CREATE INDEX idx_reservations_member      ON reservations(member_id, status);
CREATE UNIQUE INDEX idx_reservations_one_active_per_member_book
    ON reservations(book_id, member_id)
    WHERE status IN ('PENDING', 'READY_FOR_PICKUP');
CREATE INDEX idx_fines_member_status      ON fines(member_id, status);
CREATE INDEX idx_fines_loan               ON fines(loan_id);
CREATE INDEX idx_audit_created_at         ON circulation_audit_log(created_at);

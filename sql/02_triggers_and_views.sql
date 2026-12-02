-- ============================================================================
-- Digital Library and Resource Circulation Management System
-- File: sql/02_triggers_and_views.sql
-- Dialect: SQLite 3
-- ============================================================================

PRAGMA foreign_keys = ON;

-- ----------------------------------------------------------------------------
-- Clean up existing triggers and views
-- ----------------------------------------------------------------------------
DROP TRIGGER IF EXISTS trg_validate_loan_insert;
DROP TRIGGER IF EXISTS trg_after_loan_insert;
DROP TRIGGER IF EXISTS trg_validate_loan_renewal;
DROP TRIGGER IF EXISTS trg_after_loan_renewal;
DROP TRIGGER IF EXISTS trg_after_loan_return;
DROP TRIGGER IF EXISTS trg_after_fine_insert;
DROP TRIGGER IF EXISTS trg_after_fine_update;

DROP VIEW IF EXISTS v_resource_availability;
DROP VIEW IF EXISTS v_overdue_loans;
DROP VIEW IF EXISTS v_member_borrowing_history;
DROP VIEW IF EXISTS v_active_reservation_queue;
DROP VIEW IF EXISTS v_library_utilization_summary;
DROP VIEW IF EXISTS v_member_financial_summary;

-- ============================================================================
-- TRIGGERS
-- ============================================================================

-- 1. Enforce circulation rules BEFORE issuing an active loan
CREATE TRIGGER trg_validate_loan_insert
BEFORE INSERT ON loans
FOR EACH ROW
WHEN NEW.returned_at IS NULL
BEGIN
    -- Copy must not be reference-only or withdrawn
    SELECT RAISE(ABORT, 'Reference-only copies cannot be issued for external circulation.')
    FROM book_copies
    WHERE copy_id = NEW.copy_id AND is_reference_only = 1;

    SELECT RAISE(ABORT, 'Withdrawn copies cannot be issued.')
    FROM book_copies
    WHERE copy_id = NEW.copy_id AND condition_status = 'WITHDRAWN';

    -- Copy must be AVAILABLE, or RESERVED specifically for this member
    SELECT RAISE(ABORT, 'Copy is not available for checkout.')
    FROM book_copies bc
    WHERE bc.copy_id = NEW.copy_id
      AND bc.availability_status != 'AVAILABLE'
      AND NOT (
          bc.availability_status = 'RESERVED'
          AND EXISTS (
              SELECT 1
              FROM reservations r
              WHERE r.fulfilled_copy_id = NEW.copy_id
                AND r.member_id = NEW.member_id
                AND r.status = 'READY_FOR_PICKUP'
          )
      );

    -- Member must be ACTIVE and membership unexpired as of issue date
    SELECT RAISE(ABORT, 'Member account is not active.')
    FROM members
    WHERE member_id = NEW.member_id AND status != 'ACTIVE';

    SELECT RAISE(ABORT, 'Member card has expired.')
    FROM members
    WHERE member_id = NEW.member_id AND expiry_date < date(NEW.issued_at);

    -- Member must not exceed concurrent loan limit for their tier
    SELECT RAISE(ABORT, 'Member has reached maximum concurrent loan limit for their tier.')
    FROM members m
    JOIN membership_tiers mt ON mt.tier_id = m.tier_id
    WHERE m.member_id = NEW.member_id
      AND (
          SELECT COUNT(*)
          FROM loans l
          WHERE l.member_id = NEW.member_id
            AND l.returned_at IS NULL
      ) >= mt.max_concurrent_loans;

    -- Member unpaid fines must not exceed tier limit
    SELECT RAISE(ABORT, 'Member has unpaid fines exceeding the allowed tier threshold.')
    FROM members m
    JOIN membership_tiers mt ON mt.tier_id = m.tier_id
    WHERE m.member_id = NEW.member_id
      AND COALESCE((
          SELECT SUM(f.amount - f.amount_paid)
          FROM fines f
          WHERE f.member_id = NEW.member_id
            AND f.status IN ('UNPAID', 'PARTIAL')
      ), 0.0) > mt.max_unpaid_fine_limit;
END;

-- 2. Update copy status, fulfill matching hold, and log issue AFTER loan insert
CREATE TRIGGER trg_after_loan_insert
AFTER INSERT ON loans
FOR EACH ROW
WHEN NEW.returned_at IS NULL
BEGIN
    UPDATE book_copies
    SET availability_status = 'ISSUED'
    WHERE copy_id = NEW.copy_id;

    UPDATE reservations
    SET status = 'FULFILLED'
    WHERE fulfilled_copy_id = NEW.copy_id
      AND member_id = NEW.member_id
      AND status = 'READY_FOR_PICKUP';

    INSERT INTO circulation_audit_log (event_type, entity_type, entity_id, member_id, details)
    VALUES (
        'BOOK_ISSUED',
        'LOAN',
        NEW.loan_id,
        NEW.member_id,
        'Issued copy_id=' || NEW.copy_id || ', due_date=' || NEW.due_date
    );
END;

-- 3. Validate loan renewal rules
CREATE TRIGGER trg_validate_loan_renewal
BEFORE UPDATE OF due_date, renewal_count ON loans
FOR EACH ROW
WHEN OLD.returned_at IS NULL
 AND NEW.returned_at IS NULL
 AND NEW.renewal_count > OLD.renewal_count
BEGIN
    SELECT RAISE(ABORT, 'Overdue loans cannot be renewed.')
    WHERE OLD.status = 'OVERDUE';

    SELECT RAISE(ABORT, 'Maximum renewal limit reached for this membership tier.')
    FROM members m
    JOIN membership_tiers mt ON mt.tier_id = m.tier_id
    WHERE m.member_id = NEW.member_id
      AND NEW.renewal_count > mt.max_renewals;

    SELECT RAISE(ABORT, 'Cannot renew loan because another member has a pending reservation for this book.')
    FROM book_copies bc
    JOIN reservations r ON r.book_id = bc.book_id
    WHERE bc.copy_id = NEW.copy_id
      AND r.status = 'PENDING';
END;

-- 4. Audit loan renewal
CREATE TRIGGER trg_after_loan_renewal
AFTER UPDATE OF due_date, renewal_count ON loans
FOR EACH ROW
WHEN OLD.returned_at IS NULL
 AND NEW.returned_at IS NULL
 AND NEW.renewal_count > OLD.renewal_count
BEGIN
    INSERT INTO circulation_audit_log (event_type, entity_type, entity_id, member_id, details)
    VALUES (
        'LOAN_RENEWED',
        'LOAN',
        NEW.loan_id,
        NEW.member_id,
        'Renewed copy_id=' || NEW.copy_id || ', new_due_date=' || NEW.due_date || ', renewal_count=' || NEW.renewal_count
    );
END;

-- 5. Handle book return: update copy status, promote next reservation, assess overdue fine, and log
CREATE TRIGGER trg_after_loan_return
AFTER UPDATE OF returned_at ON loans
FOR EACH ROW
WHEN OLD.returned_at IS NULL AND NEW.returned_at IS NOT NULL
BEGIN
    -- Update copy condition if damaged or lost
    UPDATE book_copies
    SET condition_status = CASE
            WHEN NEW.return_condition IN ('NEW', 'GOOD', 'FAIR', 'DAMAGED') THEN NEW.return_condition
            ELSE condition_status
        END,
        availability_status = CASE
            WHEN NEW.status = 'LOST' OR NEW.return_condition = 'LOST' THEN 'LOST'
            WHEN NEW.return_condition = 'DAMAGED' THEN 'MAINTENANCE'
            WHEN EXISTS (
                SELECT 1
                FROM reservations r
                WHERE r.book_id = book_copies.book_id
                  AND r.status = 'PENDING'
            ) THEN 'RESERVED'
            ELSE 'AVAILABLE'
        END
    WHERE copy_id = NEW.copy_id;

    -- Promote earliest PENDING reservation to READY_FOR_PICKUP if copy is usable
    UPDATE reservations
    SET status = 'READY_FOR_PICKUP',
        fulfilled_copy_id = NEW.copy_id,
        notified_at = NEW.returned_at,
        expires_at = datetime(NEW.returned_at, '+3 days')
    WHERE reservation_id = (
        SELECT r.reservation_id
        FROM reservations r
        JOIN book_copies bc ON bc.book_id = r.book_id
        WHERE bc.copy_id = NEW.copy_id
          AND r.status = 'PENDING'
        ORDER BY r.queue_position ASC, r.reserved_at ASC, r.reservation_id ASC
        LIMIT 1
    )
      AND COALESCE(NEW.return_condition, 'GOOD') NOT IN ('DAMAGED', 'LOST')
      AND NEW.status != 'LOST';

    -- Automatically assess overdue fine if returned after due_date
    INSERT INTO fines (
        loan_id,
        member_id,
        fine_reason,
        days_overdue,
        daily_rate_applied,
        amount,
        amount_paid,
        status,
        assessed_at
    )
    SELECT
        NEW.loan_id,
        NEW.member_id,
        'OVERDUE',
        CAST(julianday(date(NEW.returned_at)) - julianday(NEW.due_date) AS INTEGER),
        mt.daily_fine_rate,
        ROUND(
            CAST(julianday(date(NEW.returned_at)) - julianday(NEW.due_date) AS INTEGER) * mt.daily_fine_rate,
            2
        ),
        0.0,
        'UNPAID',
        NEW.returned_at
    FROM members m
    JOIN membership_tiers mt ON mt.tier_id = m.tier_id
    WHERE m.member_id = NEW.member_id
      AND julianday(date(NEW.returned_at)) > julianday(NEW.due_date)
      AND mt.daily_fine_rate > 0
      AND NOT EXISTS (
          SELECT 1 FROM fines f WHERE f.loan_id = NEW.loan_id AND f.fine_reason = 'OVERDUE'
      );

    INSERT INTO circulation_audit_log (event_type, entity_type, entity_id, member_id, details)
    VALUES (
        'BOOK_RETURNED',
        'LOAN',
        NEW.loan_id,
        NEW.member_id,
        'Returned copy_id=' || NEW.copy_id || ', returned_at=' || NEW.returned_at || ', condition=' || COALESCE(NEW.return_condition, 'GOOD')
    );
END;

-- 6. Audit fine assessment & settlement
CREATE TRIGGER trg_after_fine_insert
AFTER INSERT ON fines
FOR EACH ROW
BEGIN
    INSERT INTO circulation_audit_log (event_type, entity_type, entity_id, member_id, details)
    VALUES (
        'FINE_ASSESSED',
        'FINE',
        NEW.fine_id,
        NEW.member_id,
        'Reason=' || NEW.fine_reason || ', amount=' || printf('%.2f', NEW.amount) || ', status=' || NEW.status
    );
END;

CREATE TRIGGER trg_after_fine_update
AFTER UPDATE OF amount_paid, status ON fines
FOR EACH ROW
WHEN OLD.amount_paid != NEW.amount_paid OR OLD.status != NEW.status
BEGIN
    INSERT INTO circulation_audit_log (event_type, entity_type, entity_id, member_id, details)
    VALUES (
        'FINE_UPDATED',
        'FINE',
        NEW.fine_id,
        NEW.member_id,
        'Status=' || NEW.status || ', paid=' || printf('%.2f', NEW.amount_paid) || '/' || printf('%.2f', NEW.amount)
    );
END;

-- ============================================================================
-- VIEWS
-- ============================================================================

-- 1. Real-time book & copy availability summary
CREATE VIEW v_resource_availability AS
SELECT
    b.book_id,
    b.isbn,
    b.title,
    b.resource_format,
    b.publication_year,
    p.name AS publisher_name,
    COALESCE((
        SELECT GROUP_CONCAT(a_ordered.full_name, ', ')
        FROM (
            SELECT a.full_name
            FROM book_authors ba
            JOIN authors a ON a.author_id = ba.author_id
            WHERE ba.book_id = b.book_id
            ORDER BY ba.author_order ASC
        ) AS a_ordered
    ), 'Unknown') AS authors,
    COALESCE((
        SELECT c.name
        FROM book_categories bc
        JOIN categories c ON c.category_id = bc.category_id
        WHERE bc.book_id = b.book_id
        ORDER BY bc.is_primary DESC, c.name ASC
        LIMIT 1
    ), 'Uncategorized') AS primary_category,
    COUNT(cp.copy_id) AS total_copies,
    SUM(CASE WHEN cp.availability_status = 'AVAILABLE' AND cp.is_reference_only = 0 THEN 1 ELSE 0 END) AS circulatable_available_copies,
    SUM(CASE WHEN cp.availability_status = 'AVAILABLE' AND cp.is_reference_only = 1 THEN 1 ELSE 0 END) AS reference_only_copies,
    SUM(CASE WHEN cp.availability_status = 'ISSUED' THEN 1 ELSE 0 END) AS issued_copies,
    SUM(CASE WHEN cp.availability_status = 'RESERVED' THEN 1 ELSE 0 END) AS reserved_copies,
    SUM(CASE WHEN cp.availability_status IN ('MAINTENANCE', 'LOST') THEN 1 ELSE 0 END) AS unavailable_copies,
    (
        SELECT COUNT(*)
        FROM reservations r
        WHERE r.book_id = b.book_id
          AND r.status IN ('PENDING', 'READY_FOR_PICKUP')
    ) AS active_reservations,
    CASE
        WHEN SUM(CASE WHEN cp.availability_status = 'AVAILABLE' AND cp.is_reference_only = 0 THEN 1 ELSE 0 END) > 0 THEN 'AVAILABLE'
        WHEN SUM(CASE WHEN cp.availability_status = 'AVAILABLE' AND cp.is_reference_only = 1 THEN 1 ELSE 0 END) > 0 THEN 'IN_LIBRARY_USE_ONLY'
        WHEN SUM(CASE WHEN cp.availability_status = 'RESERVED' THEN 1 ELSE 0 END) > 0 THEN 'HELD_FOR_RESERVATION'
        WHEN SUM(CASE WHEN cp.availability_status = 'ISSUED' THEN 1 ELSE 0 END) > 0 THEN 'ALL_COPIES_ISSUED'
        ELSE 'UNAVAILABLE'
    END AS availability_summary
FROM books b
JOIN publishers p ON p.publisher_id = b.publisher_id
LEFT JOIN book_copies cp ON cp.book_id = b.book_id
GROUP BY b.book_id, b.isbn, b.title, b.resource_format, b.publication_year, p.name;

-- 2. Currently overdue loans with accrued fine estimates
CREATE VIEW v_overdue_loans AS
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
    CAST(julianday(date('now')) - julianday(l.due_date) AS INTEGER) AS days_overdue,
    mt.daily_fine_rate,
    ROUND(
        MAX(0, CAST(julianday(date('now')) - julianday(l.due_date) AS INTEGER)) * mt.daily_fine_rate,
        2
    ) AS accrued_fine_estimate,
    l.renewal_count
FROM loans l
JOIN members m ON m.member_id = l.member_id
JOIN membership_tiers mt ON mt.tier_id = m.tier_id
JOIN book_copies cp ON cp.copy_id = l.copy_id
JOIN books b ON b.book_id = cp.book_id
WHERE l.returned_at IS NULL
  AND date('now') > l.due_date
ORDER BY days_overdue DESC, l.due_date ASC;

-- 3. Complete member borrowing history
CREATE VIEW v_member_borrowing_history AS
SELECT
    l.loan_id,
    m.member_id,
    m.card_number,
    m.full_name AS member_name,
    mt.tier_name,
    b.book_id,
    b.isbn,
    b.title AS book_title,
    b.resource_format,
    cp.copy_id,
    cp.accession_number,
    l.issued_at,
    l.due_date,
    l.returned_at,
    l.renewal_count,
    CASE
        WHEN l.returned_at IS NOT NULL THEN l.status
        WHEN date('now') > l.due_date THEN 'OVERDUE'
        ELSE l.status
    END AS effective_status,
    ROUND(
        CASE
            WHEN l.returned_at IS NOT NULL THEN julianday(l.returned_at) - julianday(l.issued_at)
            ELSE julianday('now') - julianday(l.issued_at)
        END,
        1
    ) AS days_held,
    COALESCE((
        SELECT SUM(f.amount)
        FROM fines f
        WHERE f.loan_id = l.loan_id
    ), 0.0) AS total_fine_assessed,
    COALESCE((
        SELECT SUM(f.amount - f.amount_paid)
        FROM fines f
        WHERE f.loan_id = l.loan_id AND f.status IN ('UNPAID', 'PARTIAL')
    ), 0.0) AS unpaid_fine_balance
FROM loans l
JOIN members m ON m.member_id = l.member_id
JOIN membership_tiers mt ON mt.tier_id = m.tier_id
JOIN book_copies cp ON cp.copy_id = l.copy_id
JOIN books b ON b.book_id = cp.book_id;

-- 4. Active reservation queue
CREATE VIEW v_active_reservation_queue AS
SELECT
    r.reservation_id,
    r.book_id,
    b.isbn,
    b.title AS book_title,
    r.member_id,
    m.card_number,
    m.full_name AS member_name,
    m.email AS member_email,
    r.queue_position,
    r.status,
    r.reserved_at,
    r.notified_at,
    r.expires_at,
    cp.accession_number AS held_copy_accession
FROM reservations r
JOIN books b ON b.book_id = r.book_id
JOIN members m ON m.member_id = r.member_id
LEFT JOIN book_copies cp ON cp.copy_id = r.fulfilled_copy_id
WHERE r.status IN ('PENDING', 'READY_FOR_PICKUP')
ORDER BY r.book_id ASC, r.queue_position ASC, r.reserved_at ASC;

-- 5. Category & format utilization summary (accurate loan avg via subquery for reservations)
CREATE VIEW v_library_utilization_summary AS
SELECT
    c.category_id,
    c.name AS category_name,
    c.dewey_code,
    COUNT(DISTINCT b.book_id) AS distinct_titles,
    COUNT(DISTINCT cp.copy_id) AS total_copies,
    COUNT(DISTINCT l.loan_id) AS total_loans,
    COUNT(DISTINCT CASE WHEN l.returned_at IS NULL THEN l.loan_id END) AS active_loans,
    COUNT(DISTINCT CASE WHEN l.returned_at IS NULL AND date('now') > l.due_date THEN l.loan_id END) AS overdue_loans,
    COALESCE((
        SELECT COUNT(*)
        FROM reservations r
        JOIN book_categories bc2 ON bc2.book_id = r.book_id AND bc2.is_primary = 1
        WHERE bc2.category_id = c.category_id
          AND r.status IN ('PENDING', 'READY_FOR_PICKUP')
    ), 0) AS active_reservations,
    ROUND(AVG(
        CASE
            WHEN l.returned_at IS NOT NULL THEN julianday(l.returned_at) - julianday(l.issued_at)
        END
    ), 2) AS avg_loan_duration_days,
    ROUND(
        CASE
            WHEN COUNT(DISTINCT cp.copy_id) > 0
            THEN CAST(COUNT(DISTINCT l.loan_id) AS REAL) / COUNT(DISTINCT cp.copy_id)
            ELSE 0.0
        END,
        2
    ) AS turnover_rate_per_copy
FROM categories c
LEFT JOIN book_categories bc ON bc.category_id = c.category_id AND bc.is_primary = 1
LEFT JOIN books b ON b.book_id = bc.book_id
LEFT JOIN book_copies cp ON cp.book_id = b.book_id
LEFT JOIN loans l ON l.copy_id = cp.copy_id
GROUP BY c.category_id, c.name, c.dewey_code;

-- 6. Member financial and circulation summary
CREATE VIEW v_member_financial_summary AS
SELECT
    m.member_id,
    m.card_number,
    m.full_name,
    m.email,
    mt.tier_name,
    m.status AS member_status,
    m.expiry_date,
    mt.max_concurrent_loans,
    mt.max_unpaid_fine_limit,
    (
        SELECT COUNT(*)
        FROM loans l
        WHERE l.member_id = m.member_id AND l.returned_at IS NULL
    ) AS active_loans_count,
    (
        SELECT COUNT(*)
        FROM loans l
        WHERE l.member_id = m.member_id
    ) AS lifetime_loans_count,
    COALESCE((
        SELECT SUM(f.amount - f.amount_paid)
        FROM fines f
        WHERE f.member_id = m.member_id AND f.status IN ('UNPAID', 'PARTIAL')
    ), 0.0) AS unpaid_fines,
    COALESCE((
        SELECT SUM(f.amount_paid)
        FROM fines f
        WHERE f.member_id = m.member_id
    ), 0.0) AS total_fines_paid,
    COALESCE((
        SELECT SUM(f.amount)
        FROM fines f
        WHERE f.member_id = m.member_id AND f.status = 'WAIVED'
    ), 0.0) AS total_fines_waived
FROM members m
JOIN membership_tiers mt ON mt.tier_id = m.tier_id;

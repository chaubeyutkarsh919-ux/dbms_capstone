-- ============================================================================
-- Digital Library and Resource Circulation Management System
-- File: sql/04_reports.sql
-- Purpose: Operational & Analytical Library Utilization Reports
-- ============================================================================

.headers on
.mode column

-- 1. Resource Availability Snapshot
SELECT
    book_id,
    title,
    resource_format,
    primary_category,
    total_copies,
    circulatable_available_copies AS avail_copies,
    issued_copies,
    reserved_copies,
    active_reservations,
    availability_summary
FROM v_resource_availability
ORDER BY issued_copies DESC, active_reservations DESC, title ASC;

-- 2. Overdue Books & Estimated Accrued Fines
SELECT
    loan_id,
    card_number,
    member_name,
    tier_name,
    book_title,
    accession_number,
    due_date,
    days_overdue,
    printf('$%.2f', accrued_fine_estimate) AS est_fine
FROM v_overdue_loans;

-- 3. Top Most Borrowed Titles & Demand Ratio
SELECT
    b.book_id,
    b.title,
    b.resource_format,
    COUNT(DISTINCT cp.copy_id) AS copy_count,
    COUNT(DISTINCT l.loan_id) AS total_borrows,
    COUNT(DISTINCT CASE WHEN r.status IN ('PENDING', 'READY_FOR_PICKUP') THEN r.reservation_id END) AS current_waitlist,
    ROUND(
        CAST(COUNT(DISTINCT l.loan_id) AS REAL) / MAX(1, COUNT(DISTINCT cp.copy_id)),
        2
    ) AS loans_per_copy
FROM books b
LEFT JOIN book_copies cp ON cp.book_id = b.book_id
LEFT JOIN loans l ON l.copy_id = cp.copy_id
LEFT JOIN reservations r ON r.book_id = b.book_id
GROUP BY b.book_id, b.title, b.resource_format
ORDER BY total_borrows DESC, current_waitlist DESC, b.title ASC
LIMIT 10;

-- 4. Category Utilization Summary
SELECT
    category_name,
    dewey_code,
    distinct_titles,
    total_copies,
    total_loans,
    active_loans,
    overdue_loans,
    active_reservations,
    COALESCE(avg_loan_duration_days, 0.0) AS avg_days_held,
    turnover_rate_per_copy
FROM v_library_utilization_summary
ORDER BY total_loans DESC, turnover_rate_per_copy DESC;

-- 5. Resource Format Utilization Breakdown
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
ORDER BY total_loans DESC;

-- 6. Member Borrowing & Financial Standing
SELECT
    card_number,
    full_name,
    tier_name,
    member_status,
    active_loans_count,
    lifetime_loans_count,
    printf('$%.2f', unpaid_fines) AS unpaid_fines,
    printf('$%.2f', total_fines_paid) AS fines_paid
FROM v_member_financial_summary
ORDER BY lifetime_loans_count DESC, unpaid_fines DESC;

-- 7. Fine Collection Summary by Status & Reason
SELECT
    fine_reason,
    status,
    COUNT(*) AS fine_count,
    printf('$%.2f', COALESCE(SUM(amount), 0.0)) AS total_assessed,
    printf('$%.2f', COALESCE(SUM(amount_paid), 0.0)) AS total_collected,
    printf('$%.2f', COALESCE(SUM(amount - amount_paid), 0.0)) AS outstanding_balance
FROM fines
GROUP BY fine_reason, status
ORDER BY fine_reason, status;

-- 8. Active Reservation Queue
SELECT
    reservation_id,
    book_title,
    queue_position,
    card_number,
    member_name,
    status,
    reserved_at,
    expires_at
FROM v_active_reservation_queue;

-- 9. Top-Level Domain Rollup Utilization (Recursive CTE over Category Hierarchy)
WITH RECURSIVE category_rollup (root_id, root_name, category_id) AS (
    SELECT category_id, name, category_id
    FROM categories
    WHERE parent_category_id IS NULL
    UNION ALL
    SELECT cr.root_id, cr.root_name, c.category_id
    FROM categories c
    JOIN category_rollup cr ON c.parent_category_id = cr.category_id
)
SELECT
    cr.root_name AS domain_name,
    COUNT(DISTINCT b.book_id) AS distinct_titles,
    COUNT(DISTINCT cp.copy_id) AS total_copies,
    COUNT(DISTINCT l.loan_id) AS total_loans,
    COUNT(DISTINCT CASE WHEN l.returned_at IS NULL THEN l.loan_id END) AS active_loans
FROM category_rollup cr
LEFT JOIN book_categories bc ON bc.category_id = cr.category_id AND bc.is_primary = 1
LEFT JOIN books b ON b.book_id = bc.book_id
LEFT JOIN book_copies cp ON cp.book_id = b.book_id
LEFT JOIN loans l ON l.copy_id = cp.copy_id
GROUP BY cr.root_id, cr.root_name
ORDER BY total_loans DESC, cr.root_name ASC;

-- ============================================================================
-- Digital Library and Resource Circulation Management System
-- File: sql/03_seed_data.sql
-- Dialect: SQLite 3
-- ============================================================================

PRAGMA foreign_keys = ON;

-- ----------------------------------------------------------------------------
-- 1. Membership Tiers
-- ----------------------------------------------------------------------------
INSERT INTO membership_tiers (tier_id, tier_name, max_concurrent_loans, loan_period_days, max_renewals, max_reservations, daily_fine_rate, max_unpaid_fine_limit, description) VALUES
(1, 'STUDENT',    5,  14, 2, 3, 0.50, 20.00, 'Undergraduate and graduate students'),
(2, 'FACULTY',    15, 30, 4, 6, 0.25, 50.00, 'Teaching and academic faculty members'),
(3, 'RESEARCHER', 10, 28, 3, 5, 0.50, 35.00, 'Postdoctoral and visiting researchers'),
(4, 'PUBLIC',     3,  14, 1, 2, 1.00, 15.00, 'External community and alumni borrowers');

-- ----------------------------------------------------------------------------
-- 2. Library Members
-- ----------------------------------------------------------------------------
INSERT INTO members (member_id, card_number, full_name, email, phone, address, tier_id, joined_date, expiry_date, status) VALUES
(1,  'LIB-2026-0001', 'Aarav Sharma',      'aarav.sharma@university.edu',      '+1-555-0101', '101 Campus Dr',   1, date('now', '-300 days'), date('now', '+365 days'), 'ACTIVE'),
(2,  'LIB-2026-0002', 'Maya Lin',          'maya.lin@university.edu',          '+1-555-0102', '204 Oak Hall',    1, date('now', '-250 days'), date('now', '+365 days'), 'ACTIVE'),
(3,  'LIB-2026-0003', 'Dr. Elena Rostova', 'elena.rostova@university.edu',     '+1-555-0103', '12 Faculty Row',  2, date('now', '-700 days'), date('now', '+730 days'), 'ACTIVE'),
(4,  'LIB-2026-0004', 'Marcus Vance',      'marcus.vance@university.edu',      '+1-555-0104', '88 Lab Annex',    3, date('now', '-400 days'), date('now', '+365 days'), 'ACTIVE'),
(5,  'LIB-2026-0005', 'Priya Nair',        'priya.nair@university.edu',        '+1-555-0105', '310 Pine Ave',    1, date('now', '-180 days'), date('now', '+365 days'), 'ACTIVE'),
(6,  'LIB-2026-0006', 'Prof. David Kim',   'david.kim@university.edu',         '+1-555-0106', '45 Faculty Row',  2, date('now', '-900 days'), date('now', '+730 days'), 'ACTIVE'),
(7,  'LIB-2026-0007', 'Sofia Alvarez',     'sofia.alvarez@community.org',      '+1-555-0107', '722 Maple St',    4, date('now', '-120 days'), date('now', '+245 days'), 'ACTIVE'),
(8,  'LIB-2026-0008', 'Liam O''Connor',    'liam.oconnor@university.edu',      '+1-555-0108', '19 Cedar Dorm',   1, date('now', '-200 days'), date('now', '+165 days'), 'ACTIVE'),
(9,  'LIB-2026-0009', 'Nadia Patel',       'nadia.patel@community.org',        '+1-555-0109', '512 Elm Blvd',    4, date('now', '-500 days'), date('now', '-135 days'), 'EXPIRED'),
(10, 'LIB-2026-0010', 'Ethan Brooks',      'ethan.brooks@university.edu',      '+1-555-0110', '64 Birch Way',    1, date('now', '-320 days'), date('now', '+180 days'), 'SUSPENDED');

-- ----------------------------------------------------------------------------
-- 3. Publishers
-- ----------------------------------------------------------------------------
INSERT INTO publishers (publisher_id, name, country, website, contact_email, established_year) VALUES
(1, 'MIT Press',                'United States', 'https://mitpress.mit.edu',     'orders@mitpress.mit.edu',    1962),
(2, 'O''Reilly Media',          'United States', 'https://www.oreilly.com',      'support@oreilly.com',        1978),
(3, 'Addison-Wesley',           'United States', 'https://www.pearson.com',      'academic@pearson.com',       1942),
(4, 'Cambridge University Press','United Kingdom','https://www.cambridge.org',   'info@cambridge.org',         1534),
(5, 'Springer Nature',          'Germany',       'https://www.springernature.com','customerservice@springer.com',1842),
(6, 'Oxford University Press',  'United Kingdom','https://global.oup.com',       'enquiry@oup.com',            1586);

-- ----------------------------------------------------------------------------
-- 4. Authors
-- ----------------------------------------------------------------------------
INSERT INTO authors (author_id, full_name, nationality, birth_year, biography) VALUES
(1,  'Abraham Silberschatz',   'Israeli-American', 1952, 'Professor of Computer Science at Yale University; co-author of Database System Concepts.'),
(2,  'Henry F. Korth',         'American',         1954, 'Professor of Computer Science at Lehigh University.'),
(3,  'S. Sudarshan',           'Indian',           1965, 'Professor of Computer Science and Engineering at IIT Bombay.'),
(4,  'Martin Kleppmann',       'British',          1982, 'Distributed systems researcher and author of Designing Data-Intensive Applications.'),
(5,  'Thomas H. Cormen',       'American',         1956, 'Professor Emeritus of Computer Science at Dartmouth College.'),
(6,  'Charles E. Leiserson',   'American',         1953, 'Professor of Computer Science and Engineering at MIT.'),
(7,  'Ronald L. Rivest',       'American',         1947, 'Institute Professor at MIT and co-inventor of RSA.'),
(8,  'Donald E. Knuth',        'American',         1938, 'Professor Emeritus at Stanford University; author of The Art of Computer Programming.'),
(9,  'Stuart Russell',         'British-American', 1962, 'Professor of Computer Science at UC Berkeley.'),
(10, 'Peter Norvig',           'American',         1956, 'Computer scientist and AI researcher.'),
(11, 'Robert C. Martin',       'American',         1952, 'Software engineer and author of Clean Code.'),
(12, 'Yuval Noah Harari',      'Israeli',          1976, 'Historian and professor at the Hebrew University of Jerusalem.'),
(13, 'Siddhartha Mukherjee',   'Indian-American',  1970, 'Physician, biologist, and Pulitzer Prize-winning author.'),
(14, 'Gilbert Strang',         'American',         1934, 'Mathematician and MIT professor known for linear algebra textbooks.');

-- ----------------------------------------------------------------------------
-- 5. Categories (Hierarchical Taxonomy)
-- ----------------------------------------------------------------------------
INSERT INTO categories (category_id, name, dewey_code, parent_category_id, description) VALUES
(1,  'Computer Science',            '004', NULL, 'Computing, algorithms, systems, and software'),
(2,  'Database Systems',            '005.74', 1, 'Relational theory, storage engines, and distributed data'),
(3,  'Algorithms & Data Structures','005.1',  1, 'Algorithm design, complexity, and discrete structures'),
(4,  'Artificial Intelligence',     '006.3',  1, 'Machine learning, search, and reasoning'),
(5,  'Software Engineering',        '005.12', 1, 'Architecture, craftsmanship, and testing'),
(6,  'Mathematics',                 '510', NULL, 'Pure and applied mathematics'),
(7,  'Linear Algebra',              '512.5',  6, 'Vector spaces, matrices, and numerical linear algebra'),
(8,  'History & Humanities',        '900', NULL, 'World history, sociology, and civilization'),
(9,  'Life Sciences & Medicine',    '570', NULL, 'Biology, genetics, and medical history');

-- ----------------------------------------------------------------------------
-- 6. Books
-- ----------------------------------------------------------------------------
INSERT INTO books (book_id, isbn, title, subtitle, publisher_id, publication_year, edition, language, page_count, resource_format, summary) VALUES
(1,  '978-0078022159', 'Database System Concepts',                 'Comprehensive Guide to Modern DBMS', 5, 2019, '7th', 'English', 1376, 'PHYSICAL', 'Foundational textbook covering relational model, SQL, normalization, transactions, and storage.'),
(2,  '978-1449373320', 'Designing Data-Intensive Applications',    'The Big Ideas Behind Reliable, Scalable, and Maintainable Systems', 2, 2017, '1st', 'English', 616, 'PHYSICAL', 'Deep dive into storage engines, replication, partitioning, and stream processing.'),
(3,  '978-0262046305', 'Introduction to Algorithms',               NULL, 1, 2022, '4th', 'English', 1312, 'PHYSICAL', 'Standard reference on algorithms, graph theory, dynamic programming, and NP-completeness.'),
(4,  '978-0201896831', 'The Art of Computer Programming, Vol. 1',  'Fundamental Algorithms', 3, 1997, '3rd', 'English', 672, 'REFERENCE', 'Classic encyclopedic reference on fundamental algorithms and data structures.'),
(5,  '978-0134610993', 'Artificial Intelligence: A Modern Approach', NULL, 3, 2020, '4th', 'English', 1152, 'PHYSICAL', 'Comprehensive introduction to AI agents, search, planning, probabilistic reasoning, and ML.'),
(6,  '978-0132350884', 'Clean Code',                               'A Handbook of Agile Software Craftsmanship', 3, 2008, '1st', 'English', 464, 'PHYSICAL', 'Principles and patterns for writing readable, maintainable code.'),
(7,  '978-0980232776', 'Introduction to Linear Algebra',           NULL, 4, 2023, '6th', 'English', 580, 'PHYSICAL', 'Vector spaces, eigenvalues, SVD, and applications to data science.'),
(8,  '978-0192884121', 'Sapiens: A Brief History of Humankind',    NULL, 6, 2015, '1st', 'English', 464, 'AUDIOBOOK', 'Sweeping history of human evolution, cognitive revolution, and societies.'),
(9,  '978-1476733500', 'The Gene: An Intimate History',            NULL, 6, 2016, '1st', 'English', 608, 'EBOOK', 'History and science of genetics from Mendel to CRISPR.'),
(10, '978-1492082798', 'Database Internals',                       'A Deep Dive into How Distributed Data Systems Work', 2, 2019, '1st', 'English', 374, 'EBOOK', 'B-Trees, LSM-trees, consensus protocols, and distributed transactions.');

-- ----------------------------------------------------------------------------
-- 7. Book-Authors Relationships
-- ----------------------------------------------------------------------------
INSERT INTO book_authors (book_id, author_id, author_role, author_order) VALUES
(1,  1,  'PRIMARY_AUTHOR', 1),
(1,  2,  'CO_AUTHOR',      2),
(1,  3,  'CO_AUTHOR',      3),
(2,  4,  'PRIMARY_AUTHOR', 1),
(3,  5,  'PRIMARY_AUTHOR', 1),
(3,  6,  'CO_AUTHOR',      2),
(3,  7,  'CO_AUTHOR',      3),
(4,  8,  'PRIMARY_AUTHOR', 1),
(5,  9,  'PRIMARY_AUTHOR', 1),
(5,  10, 'CO_AUTHOR',      2),
(6,  11, 'PRIMARY_AUTHOR', 1),
(7,  14, 'PRIMARY_AUTHOR', 1),
(8,  12, 'PRIMARY_AUTHOR', 1),
(9,  13, 'PRIMARY_AUTHOR', 1),
(10, 4,  'EDITOR',         1);

-- ----------------------------------------------------------------------------
-- 8. Book-Categories Relationships
-- ----------------------------------------------------------------------------
INSERT INTO book_categories (book_id, category_id, is_primary) VALUES
(1,  2, 1), (1,  1, 0),
(2,  2, 1), (2,  5, 0),
(3,  3, 1), (3,  1, 0),
(4,  3, 1), (4,  6, 0),
(5,  4, 1), (5,  1, 0),
(6,  5, 1), (6,  1, 0),
(7,  7, 1), (7,  6, 0),
(8,  8, 1),
(9,  9, 1), (9,  8, 0),
(10, 2, 1), (10, 1, 0);

-- ----------------------------------------------------------------------------
-- 9. Book Copies (Inventory Units)
-- ----------------------------------------------------------------------------
INSERT INTO book_copies (copy_id, book_id, accession_number, barcode, shelf_location, acquisition_date, condition_status, availability_status, is_reference_only) VALUES
(1,  1,  'ACC-1001', 'BC-000101', 'CS-A1-01', date('now', '-600 days'), 'GOOD', 'AVAILABLE', 0),
(2,  1,  'ACC-1002', 'BC-000102', 'CS-A1-02', date('now', '-500 days'), 'GOOD', 'AVAILABLE', 0),
(3,  1,  'ACC-1003', 'BC-000103', 'REF-A1',   date('now', '-600 days'), 'NEW',  'AVAILABLE', 1),
(4,  2,  'ACC-1004', 'BC-000201', 'CS-A2-01', date('now', '-450 days'), 'GOOD', 'AVAILABLE', 0),
(5,  2,  'ACC-1005', 'BC-000202', 'CS-A2-02', date('now', '-300 days'), 'NEW',  'AVAILABLE', 0),
(6,  3,  'ACC-1006', 'BC-000301', 'CS-B1-01', date('now', '-400 days'), 'GOOD', 'AVAILABLE', 0),
(7,  3,  'ACC-1007', 'BC-000302', 'CS-B1-02', date('now', '-350 days'), 'FAIR', 'AVAILABLE', 0),
(8,  4,  'ACC-1008', 'BC-000401', 'REF-B1',   date('now', '-800 days'), 'GOOD', 'AVAILABLE', 1),
(9,  5,  'ACC-1009', 'BC-000501', 'CS-C1-01', date('now', '-300 days'), 'GOOD', 'AVAILABLE', 0),
(10, 5,  'ACC-1010', 'BC-000502', 'CS-C1-02', date('now', '-250 days'), 'DAMAGED', 'MAINTENANCE', 0),
(11, 6,  'ACC-1011', 'BC-000601', 'CS-D1-01', date('now', '-500 days'), 'GOOD', 'AVAILABLE', 0),
(12, 6,  'ACC-1012', 'BC-000602', 'CS-D1-02', date('now', '-450 days'), 'GOOD', 'AVAILABLE', 0),
(13, 7,  'ACC-1013', 'BC-000701', 'MA-A1-01', date('now', '-200 days'), 'NEW',  'AVAILABLE', 0),
(14, 7,  'ACC-1014', 'BC-000702', 'MA-A1-02', date('now', '-200 days'), 'GOOD', 'AVAILABLE', 0),
(15, 8,  'ACC-1015', 'BC-000801', 'DIG-AUD-01', date('now', '-180 days'), 'NEW', 'AVAILABLE', 0),
(16, 9,  'ACC-1016', 'BC-000901', 'DIG-EBK-01', date('now', '-180 days'), 'NEW', 'AVAILABLE', 0),
(17, 10, 'ACC-1017', 'BC-001001', 'DIG-EBK-02', date('now', '-150 days'), 'NEW', 'AVAILABLE', 0),
(18, 10, 'ACC-1018', 'BC-001002', 'DIG-EBK-03', date('now', '-150 days'), 'NEW', 'AVAILABLE', 0);

-- ----------------------------------------------------------------------------
-- 10. Historical Returned Loans (Borrowing History)
-- ----------------------------------------------------------------------------
INSERT INTO loans (loan_id, copy_id, member_id, issued_at, due_date, returned_at, renewal_count, status, issued_by, return_condition, notes) VALUES
(1, 1,  1, datetime('now', '-90 days'), date('now', '-76 days'), datetime('now', '-78 days'), 0, 'RETURNED', 'LIBRARIAN-01', 'GOOD', 'Returned on time'),
(2, 4,  2, datetime('now', '-80 days'), date('now', '-66 days'), datetime('now', '-60 days'), 0, 'RETURNED', 'LIBRARIAN-01', 'GOOD', 'Returned 6 days late'),
(3, 6,  3, datetime('now', '-70 days'), date('now', '-40 days'), datetime('now', '-45 days'), 1, 'RETURNED', 'LIBRARIAN-02', 'GOOD', 'Renewed once'),
(4, 11, 5, datetime('now', '-60 days'), date('now', '-46 days'), datetime('now', '-47 days'), 0, 'RETURNED', 'LIBRARIAN-01', 'GOOD', NULL),
(5, 13, 4, datetime('now', '-50 days'), date('now', '-22 days'), datetime('now', '-25 days'), 0, 'RETURNED', 'LIBRARIAN-02', 'GOOD', NULL),
(6, 16, 7, datetime('now', '-45 days'), date('now', '-31 days'), datetime('now', '-27 days'), 0, 'RETURNED', 'SYSTEM',       'GOOD', 'Returned 4 days late');

-- ----------------------------------------------------------------------------
-- 11. Active & Overdue Loans (Triggers automatically set copy status = 'ISSUED')
-- ----------------------------------------------------------------------------
-- Active on-time loan: copy 1 -> member 2
INSERT INTO loans (loan_id, copy_id, member_id, issued_at, due_date, returned_at, renewal_count, status, issued_by) VALUES
(7, 1, 2, datetime('now', '-3 days'), date('now', '+11 days'), NULL, 0, 'ACTIVE', 'LIBRARIAN-01');

-- Active on-time loan: copy 4 -> member 3 (Faculty, 30 days)
INSERT INTO loans (loan_id, copy_id, member_id, issued_at, due_date, returned_at, renewal_count, status, issued_by) VALUES
(8, 4, 3, datetime('now', '-5 days'), date('now', '+25 days'), NULL, 0, 'ACTIVE', 'LIBRARIAN-01');

-- Active on-time loan: copy 5 -> member 4
INSERT INTO loans (loan_id, copy_id, member_id, issued_at, due_date, returned_at, renewal_count, status, issued_by) VALUES
(9, 5, 4, datetime('now', '-2 days'), date('now', '+26 days'), NULL, 0, 'ACTIVE', 'LIBRARIAN-02');

-- Overdue loan: copy 2 -> member 1 (due 5 days ago)
INSERT INTO loans (loan_id, copy_id, member_id, issued_at, due_date, returned_at, renewal_count, status, issued_by) VALUES
(10, 2, 1, datetime('now', '-19 days'), date('now', '-5 days'), NULL, 0, 'ACTIVE', 'LIBRARIAN-01');

-- Overdue loan: copy 6 -> member 7 (Public tier, due 8 days ago)
INSERT INTO loans (loan_id, copy_id, member_id, issued_at, due_date, returned_at, renewal_count, status, issued_by) VALUES
(11, 6, 7, datetime('now', '-22 days'), date('now', '-8 days'), NULL, 0, 'ACTIVE', 'LIBRARIAN-02');

-- Overdue loan: copy 11 -> member 8 (due 3 days ago)
INSERT INTO loans (loan_id, copy_id, member_id, issued_at, due_date, returned_at, renewal_count, status, issued_by) VALUES
(12, 11, 8, datetime('now', '-17 days'), date('now', '-3 days'), NULL, 0, 'ACTIVE', 'LIBRARIAN-01');

-- Active on-time loan: copy 9 -> member 6
INSERT INTO loans (loan_id, copy_id, member_id, issued_at, due_date, returned_at, renewal_count, status, issued_by) VALUES
(13, 9, 6, datetime('now', '-4 days'), date('now', '+26 days'), NULL, 0, 'ACTIVE', 'LIBRARIAN-02');

-- ----------------------------------------------------------------------------
-- 12. Reservations (Waitlist for popular titles where all copies are issued)
-- ----------------------------------------------------------------------------
-- Book 2 (Designing Data-Intensive Applications) has both circulatable copies (4, 5) issued
INSERT INTO reservations (reservation_id, book_id, member_id, reserved_at, queue_position, status) VALUES
(1, 2, 1, datetime('now', '-2 days'), 1, 'PENDING'),
(2, 2, 5, datetime('now', '-1 days'), 2, 'PENDING');

-- Book 1 (Database System Concepts) has both circulatable copies (1, 2) issued (copy 3 is reference-only)
INSERT INTO reservations (reservation_id, book_id, member_id, reserved_at, queue_position, status) VALUES
(3, 1, 6, datetime('now', '-1 days'), 1, 'PENDING');

-- ----------------------------------------------------------------------------
-- 13. Fines from Historical Late Returns
-- ----------------------------------------------------------------------------
-- Loan 2: Maya Lin returned 6 days late @ $0.50/day = $3.00 (PAID)
INSERT INTO fines (fine_id, loan_id, member_id, fine_reason, days_overdue, daily_rate_applied, amount, amount_paid, status, assessed_at, paid_at, payment_method) VALUES
(1, 2, 2, 'OVERDUE', 6, 0.50, 3.00, 3.00, 'PAID', datetime('now', '-60 days'), datetime('now', '-58 days'), 'CARD');

-- Loan 6: Sofia Alvarez returned 4 days late @ $1.00/day = $4.00 (UNPAID)
INSERT INTO fines (fine_id, loan_id, member_id, fine_reason, days_overdue, daily_rate_applied, amount, amount_paid, status, assessed_at) VALUES
(2, 6, 7, 'OVERDUE', 4, 1.00, 4.00, 0.00, 'UNPAID', datetime('now', '-27 days'));

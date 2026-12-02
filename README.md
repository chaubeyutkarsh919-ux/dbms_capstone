# Digital Library and Resource Circulation Management System

A normalized (3NF/BCNF) relational database system and Python CLI built with **SQLite 3** and Python's standard library (`sqlite3`, `argparse`, `unittest`) — zero external dependencies required.

## Capabilities

- **Catalog & Inventory Management:** Manage books (`PHYSICAL`, `EBOOK`, `AUDIOBOOK`, `REFERENCE`), multiple copy holdings (`book_copies`), authors (`book_authors`), publishers (`publishers`), and hierarchical categories (`categories`).
- **Membership & Tier Policies:** Track members (`ACTIVE`, `SUSPENDED`, `EXPIRED`) governed by tier rules (`STUDENT`, `FACULTY`, `RESEARCHER`, `PUBLIC`) for concurrent loan limits, loan duration, renewal caps, reservation limits, daily fine rates, and unpaid fine thresholds.
- **Circulation Lifecycle:** Atomic checkout (`issue`), renewal (`renew`), return (`return`), FIFO waitlist reservations (`reserve`, `cancel-reservation`, `expire-holds`), and reference-only protection enforced at the database level via triggers and partial unique indexes.
- **Overdue Detection & Fine Ledger:** Real-time overdue tracking (`v_overdue_loans`), automatic overdue fine assessment on late returns, partial/full fine payments, fine waivers, and blocking checkouts above the unpaid fine cap.
- **Borrowing History & Utilization Reports:** Complete historical audit via `v_member_borrowing_history`, `circulation_audit_log`, SQL reporting queries (`sql/04_reports.sql`), and aggregated utilization metrics (`v_library_utilization_summary`, `report` CLI command).

## Project Structure

```text
dbms_capstone/
├── docs/
│   └── architecture_and_er.md     # ER diagram, 1NF-BCNF proof, triggers & indexing design
├── sql/
│   ├── 01_schema.sql              # DDL: 13 normalized tables, CHECKs, FKs, indexes
│   ├── 02_triggers_and_views.sql  # 7 triggers + 6 operational & reporting views
│   ├── 03_seed_data.sql           # Realistic sample dataset
│   └── 04_reports.sql             # Standalone SQL utilization & analytical queries
├── src/library_db/
│   ├── __init__.py
│   ├── db.py                      # SQLite connection, init_db, BEGIN IMMEDIATE txns
│   ├── services.py                # Transactional domain API
│   └── cli.py                     # CLI subcommands
├── tests/
│   └── test_library_system.py     # End-to-end automated unit & integration tests
├── main.py                        # CLI launcher
└── README.md
```

## Quick Start

### 1. Initialize the database (with sample data)

```bash
python3 main.py init
```

### 2. Explore catalog, overdue books, and utilization reports

```bash
python3 main.py search -q "Database"
python3 main.py overdue
python3 main.py fines --unpaid-only
python3 main.py report
```

### 3. Perform circulation workflows

```bash
# Issue an available copy of book 7 to member 2
python3 main.py issue --book-id 7 --member-id 2

# Place a waitlist reservation on book 2 (all copies currently issued) for member 8
python3 main.py reserve --book-id 2 --member-id 8

# Return an overdue loan (auto-assesses fine & promotes next reservation if any)
python3 main.py return --loan-id 10

# View member borrowing history & pay fines
python3 main.py history --member-id 1
python3 main.py pay-fine --fine-id 2 --amount 4.00 --method CARD
```

### 4. Run raw SQL reports directly with `sqlite3`

```bash
sqlite3 data/library.db < sql/04_reports.sql
```

### 5. Run the automated test suite

```bash
python3 -m unittest discover -s tests -v
```

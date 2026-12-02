"""Convenience entrypoint for the Digital Library Management System CLI."""

from __future__ import annotations

import sys
from pathlib import Path

# Allow running `python3 main.py ...` without installing the package
sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from library_db.cli import main

if __name__ == "__main__":
    raise SystemExit(main())

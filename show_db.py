"""Show what is inside the SkillLink database (for your instructor).
Run:  python show_db.py            -> every table with its columns and rows
      python show_db.py jobs       -> only the jobs table
Private data is hidden: password hashes, profile photos and the file contents are not printed.
"""
import sqlite3
import sys

import db

HIDE = {"pw_hash", "salt", "photo", "data"}


def show(con, table, limit=30):
    cols = [r[1] for r in con.execute(f"PRAGMA table_info({table})")]
    count = con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    print("\n" + "=" * 70)
    print(f"TABLE {table}   ({count} rows)")
    print("columns:", ", ".join(cols))
    print("-" * 70)
    for row in con.execute(f"SELECT * FROM {table} LIMIT {limit}"):
        print(" | ".join(f"{c}={'<hidden>' if c in HIDE else row[c]}" for c in cols))


if __name__ == "__main__":
    con = db.connect()
    names = sys.argv[1:] or [r[0] for r in con.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
    print("Database file:", db.DB_FILE)
    for n in names:
        show(con, n)

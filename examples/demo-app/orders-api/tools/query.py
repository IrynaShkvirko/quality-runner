"""Read-only look at the demo database: python3 tools/query.py "SELECT id, name FROM orders"."""
import sqlite3
import sys
from pathlib import Path

DB = Path(__file__).resolve().parent.parent / ".data" / "orders.db"

if len(sys.argv) != 2 or not sys.argv[1].lstrip().lower().startswith("select"):
    sys.exit('usage: query.py "SELECT ..."  (read-only)')
con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
cur = con.execute(sys.argv[1])
print(" | ".join(d[0] for d in cur.description))
for row in cur:
    print(" | ".join("" if v is None else str(v) for v in row))

"""SQLite storage: applies every `migrations/*/up.sql` in folder order, then the seed data."""
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MIGRATIONS = ROOT / "migrations"

SEED = """
INSERT INTO orgs (id, name) VALUES (1, 'North Garage'), (2, 'South Garage');
INSERT INTO users (org_id, email, role, token) VALUES
  (1, 'maria.manager@north.test', 'manager', 'demo-manager-north'),
  (1, 'victor.viewer@north.test', 'viewer',  'demo-viewer-north'),
  (2, 'sam.manager@south.test',   'manager', 'demo-manager-south');
INSERT INTO orders (org_id, name, status, source) VALUES
  (1, 'Brake service',       'open',      'app'),
  (1, 'Oil change',          'open',      'app'),
  (1, 'Fleet inspection',    'completed', 'app'),
  (1, 'Tyre swap',           'cancelled', 'app'),
  (1, 'CRM-1042 Clutch job', 'open',      'crm'),
  (2, 'Brake service',       'open',      'app');
"""


def connect(path):
    con = sqlite3.connect(path, check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    return con


def reset(path):
    """Fresh database: drop the file, apply the migrations, insert the seed."""
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).unlink(missing_ok=True)
    con = connect(path)
    for up in sorted(MIGRATIONS.glob("*/up.sql")):
        con.executescript(up.read_text())
    con.executescript(SEED)
    con.commit()
    return con

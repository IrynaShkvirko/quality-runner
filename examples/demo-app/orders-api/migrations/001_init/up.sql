-- Orders of a small service shop. Two organizations share one database.
CREATE TABLE orgs (
  id         INTEGER PRIMARY KEY,
  name       TEXT NOT NULL UNIQUE
);

CREATE TABLE users (
  id         INTEGER PRIMARY KEY,
  org_id     INTEGER NOT NULL REFERENCES orgs(id),
  email      TEXT NOT NULL UNIQUE,
  role       TEXT NOT NULL CHECK (role IN ('manager', 'viewer')),
  token      TEXT NOT NULL UNIQUE
);

CREATE TABLE orders (
  id         INTEGER PRIMARY KEY,
  org_id     INTEGER NOT NULL REFERENCES orgs(id),
  name       TEXT NOT NULL,
  status     TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'completed', 'cancelled')),
  source     TEXT NOT NULL DEFAULT 'app' CHECK (source IN ('app', 'crm')),
  created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

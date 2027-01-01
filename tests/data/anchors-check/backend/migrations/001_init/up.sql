-- initial schema
CREATE TABLE orders (
  id uuid PRIMARY KEY,
  org_id uuid NOT NULL REFERENCES orgs(id),
  title text,
  status text NOT NULL DEFAULT 'open',
  note text
);
CREATE TABLE orgs (
  id uuid PRIMARY KEY,
  name text
);

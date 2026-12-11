-- DEMO-12: renaming an order. A name is unique inside one organization, ignoring case.
ALTER TABLE orders ADD COLUMN renamed_at TEXT;
ALTER TABLE orders ADD COLUMN renamed_by INTEGER REFERENCES users(id);
CREATE UNIQUE INDEX orders_org_name_ci ON orders (org_id, lower(name));

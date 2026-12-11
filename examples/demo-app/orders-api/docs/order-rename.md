# Rename an order (DEMO-12)

`PATCH /api/orders/{id}` with the body `{"name": "<new name>"}`.

## Rules

1. **Who:** only a `manager` may rename. A `viewer` gets `403`.
2. **Name:** leading and trailing spaces are removed; the result must be 1–25 characters. Otherwise `400`.
3. **Unique inside the organization:** two orders of one organization cannot have the same name, ignoring case
   ("Oil change" and "oil change" clash). Orders of different organizations may share a name. A clash answers `409`.
4. **Imported orders are read-only:** an order with `source = crm` is owned by the CRM and cannot be renamed here
   (`409`); the CRM would overwrite the name on the next sync.
5. **Cancelled orders are closed:** an order with `status = cancelled` cannot be renamed (`409`). A `completed` order
   can still be renamed, for example to fix a typo before the invoice is printed.
6. **Another organization's order** answers `404`, as if it did not exist.

On success the answer is `200` with the whole order; `renamed_at` and `renamed_by` record when and by whom.

## In the order list

A manager sees a **Rename** button next to every order they may rename (not for imported or cancelled orders).
A viewer sees no button.

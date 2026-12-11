# DEMO-12 · Rename an order

**Type:** feature · **Status:** done (in dev)

## Description

Managers create an order with a quick name ("Brake service") and later want a clearer one ("Brake service — Van 7")
so the team finds it in the list. Today the name cannot be changed at all.

Add renaming:
- a manager can rename an order from the order list;
- the name is short (it is printed on the work sheet): at most 25 characters;
- two orders of one shop must not have the same name, otherwise the team mixes them up;
- orders that came from the CRM keep the CRM's name — the CRM overwrites it on every sync anyway;
- viewers (front-desk staff) only look, they do not change orders.

## Comments

- **PM:** cancelled orders are history, leave them alone. Completed ones may still get a typo fix.
- **Dev:** API is `PATCH /api/orders/{id}`, docs in `docs/order-rename.md`.

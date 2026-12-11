"""DEMO-12: rename an order. Rules: docs/order-rename.md."""
import sqlite3

from router import router
from routes_orders import order_json

MAX_NAME = 25


@router.patch("/api/orders/{order_id}")
def rename_order(ctx, order_id):
    body = ctx.body or {}
    name = str(body.get("name", "")).strip()
    if not name or len(name) > MAX_NAME:
        return 400, {"error": f"name must be 1-{MAX_NAME} characters"}

    row = ctx.db.execute("SELECT * FROM orders WHERE id = ? AND org_id = ?",
                         (order_id, ctx.user["org_id"])).fetchone()
    if row is None:
        return 404, {"error": "order not found"}
    if row["source"] == "crm":
        return 409, {"error": "orders imported from the CRM are read-only"}
    if row["status"] == "cancelled":
        return 409, {"error": "a cancelled order cannot be renamed"}

    try:
        ctx.db.execute("UPDATE orders SET name = ?, renamed_at = datetime('now'), renamed_by = ? WHERE id = ?",
                       (name, ctx.user["id"], order_id))
        ctx.db.commit()
    except sqlite3.IntegrityError:
        return 409, {"error": "another order in your organization already has this name"}
    row = ctx.db.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
    return 200, order_json(row)

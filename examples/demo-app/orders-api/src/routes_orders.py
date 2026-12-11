"""Orders: list and view. Every request is made by a signed-in user and sees only its own organization."""
from router import router


def order_json(row):
    return {k: row[k] for k in row.keys()}


@router.get("/api/me")
def me(ctx):
    return 200, {"email": ctx.user["email"], "role": ctx.user["role"], "org_id": ctx.user["org_id"]}


@router.get("/api/orders")
def list_orders(ctx):
    rows = ctx.db.execute("SELECT * FROM orders WHERE org_id = ? ORDER BY id", (ctx.user["org_id"],)).fetchall()
    return 200, [order_json(r) for r in rows]


@router.get("/api/orders/{order_id}")
def get_order(ctx, order_id):
    row = ctx.db.execute("SELECT * FROM orders WHERE id = ? AND org_id = ?",
                         (order_id, ctx.user["org_id"])).fetchone()
    if row is None:
        return 404, {"error": "order not found"}
    return 200, order_json(row)

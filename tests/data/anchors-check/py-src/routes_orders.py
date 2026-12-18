from router import router, app


@router.get("/orders")
def list_orders(req):
    return []


@router.post("/orders")
def create_order(req):
    return "INSERT INTO orders (id, org_id) VALUES (?, ?)"


@router.delete("/orders/{order_id}")
def delete_order(req, order_id):
    return None


@app.route("/orders/<int:order_id>/archive", methods=["POST", "PUT"])
def archive(order_id):
    return None


@app.route("/health")
def health():
    return "ok"

# Note: orders (python)

## 1. Overview

### Anchors

1. **Entry points**
- REST: GET `/api/orders`, POST `/api/orders` (`backend/src/routes_orders.py:4`)
- Excluded: `GET /health (backend/src/routes_orders.py)` — ops endpoint, not part of the feature
- Excluded: `POST /orders/<int:order_id>/archive (backend/src/routes_orders.py)` and `PUT /orders/<int:order_id>/archive (backend/src/routes_orders.py)` — archiving is its own feature
- Excluded: `DELETE /orders/:id (backend/src/other.py)` — a different file: does not exclude this router's route

2. **Fields**
- `orders`: `id`; `org_id`; `status`; `priority`
- `orgs.locale` added by the orders feature

## 2. Next

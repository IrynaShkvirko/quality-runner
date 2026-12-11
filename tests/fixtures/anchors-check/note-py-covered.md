# Note: orders (python)

## 1. Overview

### Anchors

1. **Entry points**
- REST: GET `/api/orders`, POST `/api/orders`, DELETE `/api/orders/:id`, POST `/api/orders/:id/archive`, PUT `/api/orders/:id/archive`, GET `/health` (`backend/src/routes_orders.py:4`)

2. **Fields**
- `orders`: `id`; `org_id`; `status`; `priority`
- `orgs.locale` added by the orders feature

## 2. Next

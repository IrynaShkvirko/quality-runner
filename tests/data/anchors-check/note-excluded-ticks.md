# Note: orders

### Anchors

1. **Entry points**
- REST: GET `/api/orders`, POST `/api/orders` (`backend/src/routes/orders.js:5`)
- Excluded: `/orders/:id` — removed from the UI; the list uses `GET /api/orders` instead

2. **Fields**
- `orders`: `id`; `org_id`; `status`
- Excluded: `orders.priority` — set by a trigger (`trg_priority` in `002_more/up.sql`)

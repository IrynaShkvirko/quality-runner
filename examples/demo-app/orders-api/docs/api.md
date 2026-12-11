# Orders API

Base URL (local): `http://127.0.0.1:8765`. Every `/api` request carries `Authorization: Bearer <token>`; without a
valid token the answer is `401`.

## Roles

| Role | Can |
|---|---|
| `manager` | see the orders of their organization and change them |
| `viewer` | see the orders of their organization; changes nothing |

A user sees only the orders of their own organization; an order of another organization answers `404`, as if it did
not exist.

## Seeded users (local database only)

| Email | Organization | Role | Token |
|---|---|---|---|
| maria.manager@north.test | North Garage (1) | manager | `demo-manager-north` |
| victor.viewer@north.test | North Garage (1) | viewer | `demo-viewer-north` |
| sam.manager@south.test | South Garage (2) | manager | `demo-manager-south` |

## Endpoints

| Method | Path | Answer |
|---|---|---|
| `GET` | `/api/me` | the signed-in user: `email`, `role`, `org_id` |
| `GET` | `/api/orders` | the orders of the user's organization, by id |
| `GET` | `/api/orders/{id}` | one order; `404` if it does not exist or belongs to another organization |

An order: `id`, `org_id`, `name`, `status` (`open` · `completed` · `cancelled`), `source` (`app` — created here ·
`crm` — imported from the external CRM), `created_at`.

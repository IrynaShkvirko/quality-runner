# orders-api

A small orders service (Python 3.11+, standard library only).

```bash
python3 src/app.py --reset        # fresh database with the seed data, serves http://127.0.0.1:8765
```

- API: [docs/api.md](docs/api.md) · renaming an order: [docs/order-rename.md](docs/order-rename.md)
- Database: SQLite in `.data/orders.db`, schema in `migrations/*/up.sql`
- Read-only look at the data: `python3 tools/query.py "SELECT id, name, status FROM orders"`
- UI: open http://127.0.0.1:8765/ and sign in with a token from docs/api.md

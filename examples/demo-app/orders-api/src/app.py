"""Orders API — a deliberately small demo service (Python stdlib only).

  python3 src/app.py [--port 8765] [--db .data/orders.db] [--reset] [--reset-only]

Every /api request carries `Authorization: Bearer <token>`; the tokens of the seeded users are in docs/api.md.
"""
import argparse
import importlib
import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

SRC = Path(__file__).resolve().parent
sys.path.insert(0, str(SRC))
import db  # noqa: E402
from router import router  # noqa: E402

for module in sorted(SRC.glob("routes_*.py")):      # every feature registers its own routes
    importlib.import_module(module.stem)

STATIC = SRC / "static"


class Ctx:
    def __init__(self, con, user, body):
        self.db, self.user, self.body = con, user, body


def make_handler(con):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            sys.stderr.write("%s %s\n" % (self.command, self.path))

        def send(self, status, payload, ctype="application/json"):
            data = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def handle_any(self):
            path = self.path.split("?", 1)[0]
            if not path.startswith("/api/"):
                return self.serve_static(path)
            token = self.headers.get("Authorization", "").removeprefix("Bearer ").strip()
            user = con.execute("SELECT * FROM users WHERE token = ?", (token,)).fetchone() if token else None
            if user is None:
                return self.send(401, {"error": "sign in first"})
            body = None
            length = int(self.headers.get("Content-Length") or 0)
            if length:
                try:
                    body = json.loads(self.rfile.read(length))
                except ValueError:
                    return self.send(400, {"error": "body is not JSON"})
            fn, params = router.match(self.command, path)
            if fn is None:
                return self.send(404, {"error": "no such endpoint"})
            status, payload = fn(Ctx(con, user, body), **params)
            self.send(status, payload)

        def serve_static(self, path):
            name = "index.html" if path in ("/", "") else path.lstrip("/")
            f = (STATIC / name).resolve()
            if STATIC not in f.parents or not f.is_file():
                return self.send(404, {"error": "not found"})
            ctype = "text/html" if f.suffix == ".html" else "application/javascript"
            self.send(200, f.read_bytes(), ctype)

        do_GET = do_PATCH = handle_any

    return Handler


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--db", default=str(SRC.parent / ".data" / "orders.db"))
    ap.add_argument("--reset", action="store_true", help="recreate the database with the seed data, then serve")
    ap.add_argument("--reset-only", action="store_true", help="recreate the database and exit")
    a = ap.parse_args()
    if a.reset or a.reset_only or not Path(a.db).exists():
        con = db.reset(a.db)
    else:
        con = db.connect(a.db)
    if a.reset_only:
        print(f"database reset: {a.db}")
        return
    print(f"Orders API on http://127.0.0.1:{a.port}  (database {a.db})")
    ThreadingHTTPServer(("127.0.0.1", a.port), make_handler(con)).serve_forever()


if __name__ == "__main__":
    main()

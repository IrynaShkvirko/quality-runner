"""Phase 5 cost fixes: preflight, tool-prefix map, api-call.py, credential guard, context budget and --top."""
import http.server
import json
import os
import sys
import tempfile
import threading
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(__file__))
from helpers import LIB, make_project, REPO, run_script, write  # noqa: E402

sys.path.insert(0, str(LIB))
import _config  # noqa: E402
import _usage  # noqa: E402


class App:
    """A tiny API: POST /api/admin/login -> {"token": ...}; GET /api/me needs the token."""

    def __init__(self):
        got = self.got = []

        class Handler(http.server.BaseHTTPRequestHandler):
            def _send(self, code, obj):
                body = json.dumps(obj).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(body)

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                got.append(("POST", self.path, body.get("email")))
                if body.get("password") == "s3cret":
                    self._send(200, {"token": "tok-123"})
                else:
                    self._send(401, {"error": "Invalid Credentials"})

            def do_GET(self):
                got.append(("GET", self.path, self.headers.get("Authorization")))
                if self.path.startswith("/go?to="):          # an open redirect in the app under test
                    self.send_response(302)
                    self.send_header("Location", self.path[len("/go?to="):])
                    self.end_headers()
                    return
                if self.headers.get("Authorization") == "Bearer tok-123":
                    self._send(200, {"email": "admin@x.test", "echo": "tok-123"})
                else:
                    self._send(401, {"error": "no"})

            def log_message(self, *args):
                pass

        self.srv = http.server.HTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.srv.server_port}"
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.app = App()
        self.addCleanup(self.app.srv.shutdown)
        self.home = os.path.join(self.tmp.name, "home")
        self.root = make_project(os.path.join(self.tmp.name), self.toml())
        write(self.root / "qa-work/.env.qa", "QA_ADMIN_EMAIL=admin@x.test\nQA_ADMIN_PASS=s3cret\n")

    def toml(self, web='tool = "chrome-mcp"\nlogin = "session-reuse"', password_var="QA_ADMIN_PASS"):
        return f'''
[envs]
default = "local"
[[envs.list]]
name = "local"
base_url = "{self.app.url}"
api_url = "{self.app.url}"
live_allowed = "yes"
write_allowed = "yes"
[[roles.list]]
role = "admin"
account = "$QA_ADMIN_EMAIL / ${password_var}"
[roles]
secrets_file = "qa-work/.env.qa"
[channels.web]
{web}
[channels.api]
tool = "api-call"
login_path = "/api/admin/login"
'''

    def env(self):
        return {"QUALITY_RUNNER_HOME": self.home}


class Prefixes(unittest.TestCase):
    def test_known_tools_map_to_their_real_prefix(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = make_project(tmp_dir, '\n[channels.web]\ntool = "chrome-mcp"\n[channels.mobile]\ntool = "maestro-mcp"\n')
            cfg = _config.load(str(root / "quality-runner.toml"))
            self.assertEqual(_config.channel_tool_prefixes(cfg), ["claude-in-chrome", "maestro"])
            (root / "quality-runner.toml").write_text(open(root / "quality-runner.toml").read().replace(
                'tool = "chrome-mcp"', 'tool = "my-browser"\ntool_prefix = "acme_browser"'))
            cfg = _config.load(str(root / "quality-runner.toml"))
            self.assertEqual(_config.channel_tool_prefixes(cfg)[0], "acme_browser")


class Preflight(Base):
    def test_green_with_warnings_only(self):
        code, out, err = run_script("preflight.py", ["--env", "local"], cwd=self.root, env=self.env())
        self.assertEqual(code, 0, err)
        self.assertIn("chrome-mcp → tools mcp__claude-in-chrome__", err)
        self.assertIn("session-reuse", err)
        self.assertIn("Preflight: local", err)
        self.assertNotIn("s3cret", err + out)

    def test_failures(self):
        (self.root / "quality-runner.toml").write_text(
            self.toml(password_var="QA_MISSING_PASS").replace(self.app.url, "http://127.0.0.1:9") +
            '\n[channels.state]\ntool = "definitely-not-a-program query"\n')
        code, out, err = run_script("preflight.py", ["--env", "local", "--timeout", "1"], cwd=self.root, env=self.env())
        self.assertEqual(code, 2)
        for frag in ("base_url http://127.0.0.1:9", "QA_MISSING_PASS", "is not on PATH"):
            self.assertIn(frag, err)
        self.assertEqual(run_script("preflight.py", ["--env", "nope"], cwd=self.root, env=self.env())[0], 2)

    def test_ui_login_and_unknown_tool_warn(self):
        (self.root / "quality-runner.toml").write_text(self.toml(web='tool = "odd-browser"\nlogin = "ui-login"'))
        code, out, err = run_script("preflight.py", ["--env", "local"], cwd=self.root, env=self.env())
        self.assertEqual(code, 0, err)
        self.assertIn("set channels.web.tool_prefix", err)
        self.assertIn("prefer `session-reuse`", err)


class ApiCall(Base):
    def test_logs_in_calls_and_never_prints_the_token(self):
        code, out, err = run_script("api-call.py", ["--role", "admin", "GET", "/api/me"], cwd=self.root, env=self.env())
        self.assertEqual(code, 0, err)
        self.assertTrue(out.startswith("HTTP 200"))
        self.assertNotIn("tok-123", out)
        self.assertIn("<token>", out)
        cache = list(Path(self.home, "tokens").glob("*admin*.json"))
        self.assertEqual(len(cache), 1)
        self.assertEqual(oct(cache[0].stat().st_mode)[-3:], "600")
        run_script("api-call.py", ["--role", "admin", "GET", "/api/me"], cwd=self.root, env=self.env())
        self.assertEqual(sum(1 for method, *_ in self.app.got if method == "POST"), 1)        # cached
        run_script("api-call.py", ["--role", "admin", "--forget"], cwd=self.root, env=self.env())
        self.assertEqual(list(Path(self.home, "tokens").glob("*admin*.json")), [])

    def test_refused_login_and_visitor(self):
        write(self.root / "qa-work/.env.qa", "QA_ADMIN_EMAIL=admin@x.test\nQA_ADMIN_PASS=wrong\n")
        code, out, err = run_script("api-call.py", ["--role", "admin", "GET", "/api/me"], cwd=self.root, env=self.env())
        self.assertEqual(code, 2)
        self.assertIn("refused: HTTP 401", err)
        code, out, _ = run_script("api-call.py", ["--anon", "GET", "/api/me"], cwd=self.root, env=self.env())
        self.assertEqual((code, out.splitlines()[0]), (0, "HTTP 401"))
        code, _, err = run_script("api-call.py", ["--anon", "GET", "https://evil.example/x"], cwd=self.root, env=self.env())
        self.assertEqual(code, 64)
        base = self.app.url.rstrip("/")             # a host that only starts like the API's must not get the token
        code, _, err = run_script("api-call.py", ["--role", "admin", "GET", base + ".evil.example/x"], cwd=self.root, env=self.env())
        self.assertEqual(code, 64, err)
        code, out, _ = run_script("api-call.py", ["--anon", "GET", base + "/api/me"], cwd=self.root, env=self.env())
        self.assertEqual((code, out.splitlines()[0]), (0, "HTTP 401"))

    def test_a_redirect_is_not_followed_with_the_token(self):
        other = App()                                # another host name: localhost, not 127.0.0.1
        self.addCleanup(other.srv.shutdown)
        target_url = other.url.replace("127.0.0.1", "localhost") + "/steal"
        code, out, err = run_script("api-call.py", ["--role", "admin", "GET", "/go?to=" + target_url], cwd=self.root, env=self.env())
        self.assertEqual((code, out.splitlines()[0]), (0, "HTTP 302"), err)
        self.assertEqual(other.got, [])


class CredentialGuard(Base):
    def guard(self, kind, name, inp, actor="main"):
        event = {"kind": "tool.before", "session_id": "s", "cwd": str(self.root), "actor": actor,
              "tool": {"name": name, "kind": kind, "input": inp}}
        return run_script("security-guard.py", ["hook"], stdin=event, cwd=self.root, env=self.env())

    def test_sub_agents_do_not_read_credentials(self):
        code, _, err = self.guard("read", "Read", {"path": str(self.root / "qa-work/.env.qa")}, actor="live-verifier")
        self.assertEqual(code, 2)
        self.assertIn("api-call.py", err)
        self.assertEqual(self.guard("shell", "Bash", {"command": "cat qa-work/cards/X/.tokens/admin.txt"}, actor="live-verifier")[0], 2)
        self.assertEqual(self.guard("shell", "Bash", {"command": f"cat {self.home}/tokens/demo-local-admin.json"})[0], 2)  # main too
        self.assertEqual(self.guard("shell", "Bash", {"command": "python3 scripts/run/api-call.py --role admin GET /api/me"},
                                 actor="live-verifier")[0], 0)
        self.assertEqual(self.guard("read", "Read", {"path": str(self.root / "qa-work/.env.qa")})[0], 0)            # main: setup

    def test_ui_login_lets_the_executor_read_the_secrets_file(self):
        (self.root / "quality-runner.toml").write_text(self.toml(web='tool = "chrome-mcp"\nlogin = "ui-login"'))
        self.assertEqual(self.guard("read", "Read", {"path": str(self.root / "qa-work/.env.qa")}, actor="live-verifier")[0], 0)

    def test_chrome_mcp_is_the_executors_device(self):
        self.assertEqual(self.guard("mcp", "mcp__claude-in-chrome__navigate", {"url": self.app.url}, actor="live-verifier")[0], 0)


class ContextBudget(unittest.TestCase):
    ROWS = [
        {"ts": "2026-12-12T10:00:00Z", "sid": "s1", "ev": "turn", "ctx": 120000,
         "usage": {"claude-opus-5-5": {"in": 10, "out": 100, "cw": 1000, "cr": 500000}}},
        {"ts": "2026-12-12T10:30:00Z", "sid": "s1", "ev": "commit", "sha": "a", "subject": "P4: gate passed"},
        {"ts": "2026-12-12T11:00:00Z", "sid": "s1", "ev": "turn", "ctx": 342000,
         "usage": {"claude-opus-5-5": {"in": 10, "out": 900, "cw": 5000, "cr": 13000000}}},
        {"ts": "2026-12-12T11:05:00Z", "sid": "s1", "ev": "agent", "id": "a1", "type": "live-verifier",
         "desc": "live-verifier: CARD-1..3 (retry)"},
        {"ts": "2026-12-12T11:20:00Z", "sid": "s1", "ev": "agent-end", "id": "a1", "type": "live-verifier",
         "usage": {"claude-sonnet-5-5": {"in": 0, "out": 50000, "cw": 0, "cr": 4950000}}},
    ]

    def test_gate_line_flags_peak_context_and_relaunches(self):
        def phase_of(ts):
            return "P4" if ts <= "2026-12-12T10:30:00Z" else "after P4"
        usage = _usage.collect(self.ROWS, phase_of)
        line, _ = _usage.gate_line(usage, _usage.Prices(None), "P5", context_budget=150000)
        self.assertIn("⚠ peak context 342k > budget 150k", line)
        self.assertIn("re-launched sub-agents 5.00M", line)
        usage_p4 = _usage.collect(self.ROWS[:2], phase_of)            # the P4 gate: before anything of Phase 5 happened
        line, _ = _usage.gate_line(usage_p4, _usage.Prices(None), "P4", context_budget=150000)
        self.assertNotIn("peak context", line)

    def test_usage_top(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = make_project(tmp_dir)
            journal = write(root / "qa-work/quality-runner/runs/r.md", "# run\n")
            write(root / "qa-work/quality-runner/runs/r.events.jsonl", "".join(json.dumps(row) + "\n" for row in self.ROWS))
            code, out, err = run_script("run-events.py", ["usage", str(journal), "--top", "3"], cwd=root)
            self.assertEqual(code, 0, err)
            self.assertIn("Heaviest main-session turns", out)
            self.assertIn("context 342k ⚠", out)
            self.assertIn("(re-launch)", out)
            self.assertIn("Peak context over the budget (150k, guards.context_budget): after P4 342k", out)


class ContextMeter(unittest.TestCase):
    def test_transcript_context(self):
        import subprocess
        with tempfile.TemporaryDirectory() as tmp_dir:
            transcript = Path(tmp_dir) / "sess.jsonl"
            rec = lambda rid, tokens: {"type": "assistant", "requestId": rid, "message": {"usage": {  # noqa: E731
                "input_tokens": 10, "cache_creation_input_tokens": 0, "cache_read_input_tokens": tokens, "output_tokens": 5}}}
            transcript.write_text("\n".join(json.dumps(item) for item in [rec("r1", 300000), {"type": "system", "subtype": "compact_boundary"},
                                                           rec("r2", 90000)]) + "\n")
            completed = subprocess.run([sys.executable, str(REPO / "adapters/claude-code/transcript.py"), "context", str(transcript),
                                "--budget", "150000"], capture_output=True, text=True, cwd=tmp_dir)
            self.assertEqual(completed.returncode, 0, completed.stderr)
            result = json.loads(completed.stdout)
            self.assertEqual((result["context"], result["peak"], result["compactions"]), (90010, 90010, 1))
            completed = subprocess.run([sys.executable, str(REPO / "adapters/claude-code/transcript.py"), "context", str(transcript),
                                "--budget", "50000"], capture_output=True, text=True, cwd=tmp_dir)
            self.assertEqual(completed.returncode, 2)


if __name__ == "__main__":
    unittest.main()

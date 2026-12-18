"""Phase 5 cost fixes: preflight, tool-prefix map, api-call.py, credential guard, context budget and --top."""
import json
import stat

import _config
import _usage
from factories.journal import row, write_rows
from factories.transcripts import COMPACT_BOUNDARY, context_record, write_jsonl
from helpers import replaced, run_script, write
from support.adapter import transcript

ENV_FILE = "qa-work/.env.qa"
CONTEXT_ROWS = [
    row("turn", "2026-12-12T10:00:00Z", "s1", ctx=120000, usage={"claude-opus-5-5": {"in": 10, "out": 100, "cw": 1000, "cr": 500000}}),
    row("commit", "2026-12-12T10:30:00Z", "s1", sha="a", subject="P4: gate passed"),
    row("turn", "2026-12-12T11:00:00Z", "s1", ctx=342000, usage={"claude-opus-5-5": {"in": 10, "out": 900, "cw": 5000, "cr": 13000000}}),
    row("agent", "2026-12-12T11:05:00Z", "s1", id="a1", type="live-verifier", desc="live-verifier: CARD-1..3 (retry)"),
    row("agent-end", "2026-12-12T11:20:00Z", "s1", id="a1", type="live-verifier",
        usage={"claude-sonnet-5-5": {"in": 0, "out": 50000, "cw": 0, "cr": 4950000}}),
]


def phase_of(ts):
    return "P4" if ts <= "2026-12-12T10:30:00Z" else "after P4"


# --- channel tool prefixes -----------------------------------------------------------------------------------

def test_known_tools_map_to_their_real_prefix(config_for):
    cfg = config_for('\n[channels.web]\ntool = "chrome-mcp"\n[channels.mobile]\ntool = "maestro-mcp"\n')

    assert _config.channel_tool_prefixes(cfg) == ["claude-in-chrome", "maestro"]


def test_an_unknown_tool_takes_its_configured_prefix(config_for):
    cfg = config_for('\n[channels.web]\ntool = "my-browser"\ntool_prefix = "acme_browser"\n[channels.mobile]\ntool = "maestro-mcp"\n')

    assert _config.channel_tool_prefixes(cfg)[0] == "acme_browser"


# --- preflight -----------------------------------------------------------------------------------------------

def test_green_with_warnings_only(live_api_project):
    code, out, err = live_api_project.run("preflight.py", "--env", "local")

    assert code == 0, err
    assert "chrome-mcp → tools mcp__claude-in-chrome__" in err
    assert "session-reuse" in err
    assert "Preflight: local" in err
    assert "s3cret" not in err + out


def test_failures(live_api_project):
    config = live_api_project.root / "quality-runner.toml"
    live_api_project.configure(password_var="QA_MISSING_PASS")
    config.write_text(replaced(config.read_text(), (live_api_project.api.url, "http://127.0.0.1:9"))
                      + '\n[channels.state]\ntool = "definitely-not-a-program query"\n')
    code, _, err = live_api_project.run("preflight.py", "--env", "local", "--timeout", "1")

    assert code == 2
    for fragment in ("base_url http://127.0.0.1:9", "QA_MISSING_PASS", "is not on PATH"):
        assert fragment in err


def test_unknown_env_fails(live_api_project):
    assert live_api_project.run("preflight.py", "--env", "nope")[0] == 2


def test_ui_login_and_unknown_tool_warn(live_api_project):
    live_api_project.configure(web='tool = "odd-browser"\nlogin = "ui-login"')
    code, _, err = live_api_project.run("preflight.py", "--env", "local")

    assert code == 0, err
    assert "set channels.web.tool_prefix" in err
    assert "prefer `session-reuse`" in err


# --- api-call.py ---------------------------------------------------------------------------------------------

def test_logs_in_calls_and_never_prints_the_token(live_api_project):
    code, out, err = live_api_project.run("api-call.py", "--role", "admin", "GET", "/api/me")
    cache = list((live_api_project.home / "tokens").glob("*admin*.json"))

    assert code == 0, err
    assert out.startswith("HTTP 200")
    assert "tok-123" not in out
    assert "<token>" in out
    assert len(cache) == 1
    assert stat.S_IMODE(cache[0].stat().st_mode) == 0o600


def test_the_token_is_cached_and_forgotten(live_api_project):
    live_api_project.run("api-call.py", "--role", "admin", "GET", "/api/me")
    live_api_project.run("api-call.py", "--role", "admin", "GET", "/api/me")
    logins = live_api_project.api.logins()
    live_api_project.run("api-call.py", "--role", "admin", "--forget")

    assert logins == 1                                   # the second call used the cached token
    assert list((live_api_project.home / "tokens").glob("*admin*.json")) == []


def test_refused_login(live_api_project):
    write(live_api_project.root / ENV_FILE, "QA_ADMIN_EMAIL=admin@x.test\nQA_ADMIN_PASS=wrong\n")
    code, _, err = live_api_project.run("api-call.py", "--role", "admin", "GET", "/api/me")

    assert code == 2
    assert "refused: HTTP 401" in err


def test_a_visitor_call_carries_no_token(live_api_project):
    code, out, _ = live_api_project.run("api-call.py", "--anon", "GET", "/api/me")
    full_code, full, _ = live_api_project.run("api-call.py", "--anon", "GET", live_api_project.api.url + "/api/me")

    assert (code, out.splitlines()[0]) == (0, "HTTP 401")
    assert (full_code, full.splitlines()[0]) == (0, "HTTP 401")


def test_a_host_outside_the_api_is_refused(live_api_project):
    assert live_api_project.run("api-call.py", "--anon", "GET", "https://evil.example/x")[0] == 64


def test_a_host_that_only_starts_like_the_api_gets_no_token(live_api_project):
    code, _, err = live_api_project.run("api-call.py", "--role", "admin", "GET", live_api_project.api.url + ".evil.example/x")

    assert code == 64, err


def test_a_redirect_is_not_followed_with_the_token(live_api_project, other_api):
    target_url = other_api.url.replace("127.0.0.1", "localhost") + "/steal"
    code, out, err = live_api_project.run("api-call.py", "--role", "admin", "GET", "/go?to=" + target_url)

    assert (code, out.splitlines()[0]) == (0, "HTTP 302"), err
    assert other_api.requests == []


# --- the credential guard ------------------------------------------------------------------------------------

def test_sub_agents_do_not_read_credentials(live_api_project):
    code, _, err = live_api_project.guard("read", "Read", {"path": str(live_api_project.root / ENV_FILE)}, actor="live-verifier")

    assert code == 2
    assert "api-call.py" in err


def test_token_files_are_off_limits(live_api_project):
    home = live_api_project.home

    assert live_api_project.guard("shell", "Bash", {"command": "cat qa-work/cards/X/.tokens/admin.txt"}, actor="live-verifier")[0] == 2
    assert live_api_project.guard("shell", "Bash", {"command": f"cat {home}/tokens/demo-local-admin.json"})[0] == 2  # main too


def test_the_verifier_logs_in_through_api_call_and_main_reads_the_secrets_for_setup(live_api_project):
    api_call = {"command": "python3 scripts/run/api-call.py --role admin GET /api/me"}

    assert live_api_project.guard("shell", "Bash", api_call, actor="live-verifier")[0] == 0
    assert live_api_project.guard("read", "Read", {"path": str(live_api_project.root / ENV_FILE)})[0] == 0


def test_ui_login_lets_the_executor_read_the_secrets_file(live_api_project):
    live_api_project.configure(web='tool = "chrome-mcp"\nlogin = "ui-login"')

    assert live_api_project.guard("read", "Read", {"path": str(live_api_project.root / ENV_FILE)}, actor="live-verifier")[0] == 0


def test_chrome_mcp_is_the_executors_device(live_api_project):
    navigate = {"url": live_api_project.api.url}

    assert live_api_project.guard("mcp", "mcp__claude-in-chrome__navigate", navigate, actor="live-verifier")[0] == 0


# --- context budget ------------------------------------------------------------------------------------------

def test_gate_line_flags_peak_context_and_relaunches():
    line, _ = _usage.gate_line(_usage.collect(CONTEXT_ROWS, phase_of), _usage.Prices(None), "P5", context_budget=150000)

    assert "⚠ peak context 342k > budget 150k" in line
    assert "re-launched sub-agents 5.00M" in line


def test_the_p4_gate_sees_no_peak_of_phase_5():
    line, _ = _usage.gate_line(_usage.collect(CONTEXT_ROWS[:2], phase_of), _usage.Prices(None), "P4", context_budget=150000)

    assert "peak context" not in line


def test_usage_top(root):
    journal = write(root / "qa-work/quality-runner/runs/r.md", "# run\n")
    write_rows(root / "qa-work/quality-runner/runs/r.events.jsonl", CONTEXT_ROWS)
    code, out, err = run_script("run-events.py", ["usage", str(journal), "--top", "3"], cwd=root)

    assert code == 0, err
    for fragment in ("Heaviest main-session turns", "context 342k ⚠", "(re-launch)",
                     "Peak context over the budget (150k, guards.context_budget): after P4 342k"):
        assert fragment in out


def test_transcript_context(tmp_path):
    path = write_jsonl(tmp_path / "sess.jsonl", [context_record("r1", 300000), COMPACT_BOUNDARY, context_record("r2", 90000)])
    code, out, err = transcript(["context", str(path), "--budget", "150000"], tmp_path)
    result = json.loads(out)

    assert code == 0, err
    assert (result["context"], result["peak"], result["compactions"]) == (90010, 90010, 1)
    assert transcript(["context", str(path), "--budget", "50000"], tmp_path)[0] == 2

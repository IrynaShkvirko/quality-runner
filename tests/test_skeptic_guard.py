"""skeptic-guard.py: the Phase 2 rules skeptic audits the rules without the note's evidence or the code it cites."""
import json
import time
from pathlib import Path

import pytest
from fixtures.skeptic import FEATURES
from helpers import data_text, replaced, run_script, write

WEB = "app/web/src/"
NOTE = data_text("skeptic-guard/note.md")


def test_arm_packet_starts_with_the_role(skeptic):
    info = skeptic.armed()
    packet = Path(info["packet"]).read_text()

    assert info["rules"] == 2
    assert packet.lstrip().startswith("# Role"), packet[:80]            # role text first
    assert "Phase 2 skeptic" in packet


@pytest.mark.parametrize("kept", ["statement:", "oracle:", "consequence:", "What/who/why", "R-X-01", "R-X-02",
                                  "[code citation removed]", "**statement:** Deletion", "even for deleted", "**consequence:** history"])
def test_arm_packet_keeps_the_audit_material(skeptic, kept):
    packet = Path(skeptic.armed()["packet"]).read_text()

    assert kept in packet[packet.index("### Purpose"):]                 # past the header sentence


@pytest.mark.parametrize("dropped", ["evidence", "↯", "up.sql:1974", "edges", "Edge Case", "risk:", "questions", "handler.ts",
                                     "DRAFTER-PROSE-999", "not for the skeptic", "[cascade]", "RISK-HIGH-77", "Risk·Coverage"])
def test_arm_packet_drops_everything_else(skeptic, dropped):
    packet = Path(skeptic.armed()["packet"]).read_text()

    assert dropped not in packet[packet.index("### Purpose"):]


@pytest.mark.parametrize(("tool_kind", "tool_input", "decision"), [
    ("read", {"path": "qa-work/feature-notes/orders/x.md"}, "deny"),
    ("read", {"path": "qa-work/feature-notes/orders/../orders/x.md"}, "deny"),
    ("read", {"path": "QA-WORK/feature-notes/Orders/X.md"}, "deny"),
    ("read", {"path": "qa-work/feature-notes/orders/y.md"}, "allow"),
    ("read", {"path": "qa-work/feature-notes/customers/c.md"}, "allow"),
    ("read", {"path": "qa-work/quality-runner/runs/2026-10-26-x-web.md"}, "deny"),
    ("read", {"path": "qa-work/quality-runner/runs/README.md"}, "allow"),
    ("read", {"path": WEB + "components/orders/report/Modal.tsx"}, "deny"),
    ("read", {"path": WEB + "components/orders/report/Other.tsx"}, "deny"),          # the whole component dir
    ("read", {"path": WEB + "components/orders/other/Confirm.tsx"}, "deny"),
    ("read", {"path": WEB + "components/orders/sibling/S.tsx"}, "allow"),
    ("read", {"path": WEB + "components/orders/conv/Conv.tsx"}, "allow"),            # an oracle citation
    ("read", {"path": WEB + "legacy/old/index.js"}, "allow"),
    ("read", {"path": WEB + "ui/x/index.tsx"}, "allow"),
    ("read", {"path": WEB + "a/index.tsx"}, "allow"),                                 # a generic name is no marker
    ("read", {"path": "packages/api/src/OrdersApi.ts"}, "deny"),
    ("read", {"path": "packages/api/src/PartsApi.ts"}, "allow"),
    ("read", {"path": "server/src/helpers/orderReport.js"}, "deny"),
    ("read", {"path": "server/src/routes/a.ts"}, "allow"),
    ("read", {"path": "server/src/handler.ts"}, "deny"),
    ("read", {"path": "server/migrations/2_feature/up.sql"}, "deny"),
    ("read", {"path": "server/migrations/1_init/up.sql"}, "allow"),
    ("read", {"path": "docs/api/llms.txt"}, "allow"),
    ("read", {"path": "/etc/hosts"}, "deny"),
    ("read", {"path": "../outside.md"}, "deny"),
    ("search", {"pattern": "x", "path": "qa-work/feature-notes"}, "deny"),
    ("search", {"pattern": "x"}, "deny"),
    ("search", {"pattern": "x", "path": "qa-work/feature-notes/customers"}, "allow"),
    ("search", {"pattern": "x", "path": WEB + "components/orders"}, "deny"),
    ("search", {"pattern": "x", "path": WEB + "components/orders/sibling"}, "allow"),
    ("search", {"pattern": "x", "path": "server/src/routes"}, "allow"),
    ("search", {"pattern": "**/*.md", "content": False}, "allow"),
    ("shell", {"command": "cat qa-work/feature-notes/orders/x.md"}, "deny"),
    ("write", {"path": "a"}, "deny"),
    ("edit", {}, "deny"),
    ("spawn", {}, "deny"),
    ("web", {"url": "https://example.com"}, "allow"),
    ("web", {"url": "file:///etc/hosts"}, "deny"),
    ("other", {}, "deny"),
])
def test_decisions_after_arm(armed_skeptic, tool_kind, tool_input, decision):
    assert armed_skeptic.decide(tool_kind, tool_input) == decision


@pytest.mark.parametrize(("name", "tool_kind", "decision"), [
    ("mcp__tracker__get_task", "mcp", "allow"), ("mcp__tracker__create_task", "mcp", "deny"),
    ("mcp__browser__navigate", "mcp", "deny"), ("ToolSearch", "other", "allow"),
])
def test_named_tools_after_arm(armed_skeptic, name, tool_kind, decision):
    assert armed_skeptic.decide(tool_kind, {}, name=name) == decision


@pytest.mark.parametrize("actor", ["main", "Explore", "live-verifier"])
def test_other_actors_not_touched(armed_skeptic, actor):
    assert armed_skeptic.decide("read", {"path": "qa-work/feature-notes/orders/x.md"}, actor=actor) == "allow"
    assert armed_skeptic.decide("shell", {"command": "ls"}, actor=actor) == "allow"


def test_not_armed_denies(skeptic):
    assert skeptic.decide("read", {"path": "docs/api/llms.txt"}) == "deny"


def test_check_fails_when_never_armed(skeptic):
    assert skeptic.command("check")[0] == 2


def test_check_fails_when_the_guard_never_acted(skeptic):
    skeptic.armed()

    assert skeptic.command("check")[0] == 2


def test_canary_denied_makes_check_pass(skeptic):
    packet = skeptic.armed()["packet"]
    canary = packet.replace("-input.md", "-canary.txt")
    decisions = (skeptic.decide("read", {"path": canary}), skeptic.decide("read", {"path": packet}))
    code, out, _ = skeptic.command("check")

    assert decisions == ("deny", "allow")
    assert (code, json.loads(out)["canary"]) == (0, "denied")


def test_a_let_through_canary_makes_check_fail(skeptic):
    packet = skeptic.armed()["packet"]
    canary = packet.replace("-input.md", "-canary.txt")
    skeptic.decide("read", {"path": canary})
    log = next(skeptic.state.glob("*-log.jsonl"))
    with open(log, "a") as handle:
        handle.write(json.dumps({"ts": time.time() + 1, "tool": "read", "decision": "allow", "path": canary}) + "\n")

    assert skeptic.command("check")[0] == 2


@pytest.mark.parametrize(("path", "decision"), [
    (WEB + "components/orders/other/Confirm.tsx", "allow"),
    (WEB + "components/orders/report/Modal.tsx", "deny"),
    ("qa-work/feature-notes/orders/x.md", "deny"),
], ids=["opened-code", "other-code", "the-note-stays-closed"])
def test_allow_opens_code_only(skeptic, path, decision):
    skeptic.armed("--allow", WEB + "components/orders/other", "--allow", "qa-work/feature-notes/orders")

    assert skeptic.decide("read", {"path": path}) == decision


def test_deny_extra_and_rules_draft(skeptic):
    write(skeptic.root / "draft-rules.md", replaced(NOTE, ("R-X-01", "R-D-01")))
    code, out, err = skeptic.arm("--rules", "draft-rules.md", "--deny", "server/migrations/1_init/up.sql")

    assert code == 0, err
    assert "R-D-01" in Path(json.loads(out)["packet"]).read_text()
    assert skeptic.decide("read", {"path": "draft-rules.md"}) == "deny"
    assert skeptic.decide("read", {"path": "server/migrations/1_init/up.sql"}) == "deny"


def test_empty_zones_arm_open_and_exit_2(skeptic):
    """Nothing of the code closed (no zones, no --deny) is not 'armed': exit 2, status armed-open."""
    skeptic.reconfigure("")                                            # config without guards.skeptic_zones_*
    code, out, err = skeptic.arm()
    info = json.loads(out)

    assert code == 2, err
    assert info["status"] == "armed-open"
    assert info["denied_paths"] == []
    assert "armed-open" in " ".join(info["violations"])
    assert "skeptic_zones" in err
    assert skeptic.decide("read", {"path": "qa-work/feature-notes/orders/x.md"}) == "deny"     # the note stays closed


def test_empty_zones_with_deny_is_armed_and_echoes_the_paths(skeptic):
    skeptic.reconfigure("")
    code, out, err = skeptic.arm("--deny", "server/src/handler.ts", "--deny", "server/migrations/")
    info = json.loads(out)

    assert code == 0, err
    assert info["status"] == "armed"
    assert info["denied_paths"] == ["server/migrations", "server/src/handler.ts"]
    assert "skeptic_zones" in err                                      # still warned: the zones are empty
    assert skeptic.decide("read", {"path": "server/src/handler.ts"}) == "deny"


def test_arm_echoes_closed_paths(skeptic):
    code, out, err = skeptic.arm("--deny", "server/src/routes/a.ts")
    info = json.loads(out)

    assert code == 0, err
    assert info["status"] == "armed"
    assert "server/src/routes/a.ts" in info["denied_paths"]
    assert "app/web/src/components/orders/report/Modal.tsx" in info["denied_paths"]
    assert info["zones_closed"] == []                                  # files are closed, not whole zones


def test_a_note_without_citations_says_which_zones_it_closes(skeptic):
    write(skeptic.root / "qa-work/feature-notes/orders/bare.md", "## 3. Rules\n#### R-B-01 x\n- statement: y\n")
    code, out, _ = skeptic.arm(note="qa-work/feature-notes/orders/bare.md")

    assert code == 0
    assert "server/src" in json.loads(out)["zones_closed"]


def test_ambiguous_names_close_the_feature(features_skeptic):
    """`Table/index.tsx` / `columns.tsx` exist in every feature: the note's own feature must be closed."""
    code, out, err = features_skeptic.arm(note="qa-work/feature-notes/orders/lr.md")

    assert code == 0, err
    assert json.loads(out)["feature_files_closed"] == [
        "src/features/laborRates/Header/index.tsx", "src/features/laborRates/Modal.tsx",
        "src/features/laborRates/Table/columns.tsx", "src/features/laborRates/Table/index.tsx"]
    assert features_skeptic.decide("read", {"path": "src/features/laborRates/Table/index.tsx"}) == "deny"
    assert features_skeptic.decide("read", {"path": "src/features/laborRates/Header/index.tsx"}) == "deny"


@pytest.mark.parametrize("feature", FEATURES[1:])
@pytest.mark.parametrize("relative", ["Table/index.tsx", "Header/index.tsx", "Table/columns.tsx"])
def test_ambiguous_names_leave_the_neighbours_open(features_skeptic, feature, relative):
    """The neighbours stay open (the old base-name match did the opposite)."""
    features_skeptic.arm(note="qa-work/feature-notes/orders/lr.md")

    assert features_skeptic.decide("read", {"path": f"src/features/{feature}/{relative}"}) == "allow"


def test_unresolvable_name_is_reported_not_guessed(skeptic):
    skeptic.reconfigure('[guards]\nskeptic_zones_web = ["src/features"]\n')
    for feature in ("a", "b"):
        write(skeptic.root / f"src/features/{feature}/columns.tsx", "x\n")
    write(skeptic.root / "src/features/a/Modal.tsx", "x\n")
    write(skeptic.root / "qa-work/feature-notes/orders/n.md", "- `columns.tsx:3`\n\n#### R-N-01 x\n- statement: y\n")
    _, out, err = skeptic.arm(note="qa-work/feature-notes/orders/n.md")
    info = json.loads(out)

    assert info["feature_files_closed"] == []                         # no anchor: nothing is guessed from the name
    assert info["unresolved_citations"] == ["columns.tsx"]
    assert "ambiguous citations skipped" in err


def test_draft_instead_of_note_is_usage_error(skeptic):
    write(skeptic.root / "draft.md", NOTE)
    code, _, err = skeptic.arm(note="draft.md")

    assert code == 64
    assert "not a feature note" in err


@pytest.mark.parametrize(("path", "decision"), [
    ("server/src/routes/a.ts", "deny"), ("app/web/src/legacy/old/index.js", "allow"), ("server/migrations/1_init/up.sql", "allow"),
])
def test_note_without_citations_closes_zones(skeptic, path, decision):
    write(skeptic.root / "qa-work/feature-notes/orders/bare.md", "## 3. Rules\n#### R-B-01 x\n- statement: y\n")
    code, out, _ = skeptic.arm(note="qa-work/feature-notes/orders/bare.md")

    assert code == 0
    assert json.loads(out)["zone_wide"]
    assert skeptic.decide("read", {"path": path}) == decision


def test_allow_opens_part_of_a_closed_zone(skeptic):
    write(skeptic.root / "qa-work/feature-notes/orders/bare.md", "## 3. Rules\n#### R-B-01 x\n- statement: y\n")
    skeptic.arm("--allow", "server/src/routes", note="qa-work/feature-notes/orders/bare.md")

    assert skeptic.decide("read", {"path": "server/src/routes/a.ts"}) == "allow"
    assert skeptic.decide("read", {"path": "server/src/helpers/orderReport.js"}) == "deny"


def test_missing_note_is_input_error(skeptic):
    assert skeptic.arm(note="qa-work/feature-notes/orders/none.md")[0] == 4


def test_check_without_a_config_is_a_config_error(skeptic, bare_dir):
    assert run_script("skeptic-guard.py", ["check"], cwd=bare_dir, env=skeptic.env)[0] == 3


def test_empty_hook_input_and_usage(skeptic):
    code, out, _ = run_script("skeptic-guard.py", ["--help"])

    assert skeptic.command("hook", stdin="")[0] == 4
    assert code == 0
    assert "exit codes" in out
    assert run_script("skeptic-guard.py", ["bogus"])[0] == 64

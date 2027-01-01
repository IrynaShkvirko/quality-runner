"""output-hygiene.py (Claude Code adapter): large QA files are read in parts, rewrites go through the tools, screenshots
are rationed in Phase 5, and configured tools' long outputs are capped into a file."""
import re

import pytest
from factories.qa_files import front_matter, p5_card, p5_closed, p5_plan
from helpers import replaced, write
from support.adapter import HygieneProject, output_hygiene

SID = HygieneProject.SESSION
BIG, NOTE = HygieneProject.BIG_CASES, HygieneProject.NOTE
PLAN = front_matter(status="in-progress") + p5_plan(SID, 2)
CARD = p5_card(SID, 1, "")
LONG = "r" * 20000
SHOT = "qa-work/quality-runner/runs/shots/1.png"


def read_shot(hygiene, **who):
    return hygiene.pre("Read", {"file_path": f"{hygiene.root}/{SHOT}"}, **who)


@pytest.mark.parametrize(("tool", "tool_input", "decision"), [
    ("Read", lambda root: {"file_path": f"{root}/{BIG}"}, "deny"),
    ("Read", lambda root: {"file_path": f"{root}/{BIG}", "offset": 100, "limit": 200}, "allow"),
    ("Read", lambda root: {"file_path": f"{root}/{BIG}", "limit": 2000}, "deny"),
    ("Read", lambda root: {"file_path": f"{root}/qa-work/test-cases/orders/small.md"}, "allow"),
    ("Read", lambda root: {"file_path": NOTE}, "deny"),
    ("Read", lambda root: {"file_path": f"{root}/skills/x/SKILL.md"}, "allow"),
    ("Bash", lambda root: {"command": f"cat {BIG}"}, "deny"),
    ("Bash", lambda root: {"command": f"cd {root} && cat {NOTE}"}, "deny"),
    ("Bash", lambda root: {"command": f"cat -n {BIG}"}, "deny"),
    ("Bash", lambda root: {"command": f'cat "{BIG}"'}, "deny"),
    ("Bash", lambda root: {"command": f"cat {BIG} | grep TC-5"}, "allow"),
    ("Bash", lambda root: {"command": f"cat {BIG} > /tmp/copy.md"}, "allow"),
    ("Bash", lambda root: {"command": f"cat {BIG} | python3 -c 'import sys'"}, "allow"),
    ("Bash", lambda root: {"command": f"sed -n 1,80p {BIG}"}, "allow"),
    ("Bash", lambda root: {"command": f"python3 scripts/cases/tc.py show {BIG} TC-5.1"}, "allow"),
    ("Bash", lambda root: {"command": f"git commit -m 'more {BIG}'"}, "allow"),
], ids=["read-whole-case-file", "read-a-range", "read-a-huge-range", "read-a-small-file", "read-the-note-relative",
        "read-other-file", "cat-case-file", "cat-note-after-cd", "cat-n", "cat-quoted", "cat-into-grep", "cat-into-a-file",
        "cat-into-python", "sed-a-range", "tc-show", "path-in-a-commit-message"])
def test_read_and_cat(hygiene, tool, tool_input, decision):
    assert hygiene.pre(tool, tool_input(hygiene.root)) == decision


@pytest.mark.parametrize(("path", "reader"), [(BIG, "tc.py toc"), (NOTE, "note-section.py")], ids=["cases", "note"])
def test_deny_names_the_part_wise_reader(hygiene, path, reader):
    assert reader in hygiene.deny_reason("Read", {"file_path": f"{hygiene.root}/{path}"})


@pytest.mark.parametrize(("path", "content", "decision"), [
    (BIG, lambda big: replaced(big, ("line 5 ", "line 5 changed ")), "deny"),
    (BIG, lambda big: "\n".join(f"new content {number} " + "y" * 30 for number in range(900)), "allow"),
    (BIG, lambda big: "\n".join(line if number % 3 else "---\n\n**Steps:**"
                                for number, line in enumerate("\n".join(f"new content {count} " + "y" * 30
                                                                         for count in range(900)).split("\n"))), "allow"),
    ("qa-work/test-cases/orders/new.md", lambda big: big, "allow"),
    (NOTE, lambda big: big, "deny"),
], ids=["rewrite-of-a-large-file", "fresh-content", "fresh-template", "new-file", "rewrite-of-the-note"])
def test_write(hygiene, path, content, decision):
    assert hygiene.pre("Write", {"file_path": f"{hygiene.root}/{path}", "content": content(hygiene.big)}) == decision


def test_frames_outside_the_window_are_not_counted(hygiene):
    write(hygiene.journal, front_matter(status="done"))

    assert read_shot(hygiene) == "allow"


def test_frames_in_phase_5_window(hygiene):
    write(hygiene.journal, PLAN)

    assert [read_shot(hygiene) for _ in range(3)] == ["allow", "allow", "deny"]


def test_a_new_card_resets_the_counter(hygiene):
    write(hygiene.journal, PLAN)
    [read_shot(hygiene) for _ in range(3)]
    write(hygiene.journal, PLAN + CARD)

    assert read_shot(hygiene) == "allow"


def test_each_sub_agent_has_its_own_count(hygiene):
    write(hygiene.journal, PLAN + CARD)
    first_agent = [read_shot(hygiene, agent="live-verifier", agent_id="v1") for _ in range(3)]

    assert first_agent == ["allow", "allow", "deny"]
    assert read_shot(hygiene, agent="live-verifier", agent_id="v2") == "allow"
    assert hygiene.pre("mcp__device__screenshot", {}, agent="live-verifier", agent_id="v1") == "deny"


def test_another_sessions_window_does_not_count(hygiene):
    write(hygiene.journal, PLAN)
    [read_shot(hygiene) for _ in range(3)]

    assert read_shot(hygiene, session_id="other") == "allow"


def test_a_closed_and_restarted_plan_starts_a_new_window(hygiene):
    write(hygiene.journal, PLAN)
    [read_shot(hygiene) for _ in range(3)]
    write(hygiene.journal, PLAN + p5_closed(SID) + p5_plan(SID, 2))

    assert read_shot(hygiene) == "allow"


def test_frame_tool_only_when_configured(hygiene):
    write(hygiene.journal, PLAN)

    assert [hygiene.pre("mcp__other__screenshot", {}) for _ in range(3)][-1] == "allow"


# -- post ---------------------------------------------------------------------------------------------------

def test_post_caps_a_configured_tools_content_list(hygiene):
    new = hygiene.post("mcp__x__tracker_search", [{"type": "text", "text": LONG}])

    assert isinstance(new, list)
    assert len(new[0]["text"]) < 6500
    assert "qa-work/.tool-output/" in new[0]["text"]


def test_post_caps_a_result_object_and_keeps_its_shape(hygiene):
    new = hygiene.post("mcp__tracker__get", {"content": [{"type": "text", "text": LONG}], "isError": False})

    assert isinstance(new, dict)
    assert "isError" in new


def test_post_caps_a_plain_string(hygiene):
    assert isinstance(hygiene.post("mcp__tracker__get", LONG), str)


@pytest.mark.parametrize(("tool", "response"), [
    ("mcp__tracker__get", [{"type": "text", "text": "ok"}]),
    ("mcp__browser__snapshot", [{"type": "text", "text": LONG}]),
    ("mcp__tracker__x", [{"type": "text", "text": LONG}, {"type": "image", "data": "x"}]),
], ids=["short-output", "tool-not-configured", "output-with-an-image"])
def test_post_leaves_output_as_it_is(hygiene, tool, response):
    assert hygiene.post(tool, response) is None


def test_post_two_outputs_two_files(hygiene):
    paths = [re.search(r"`(qa-work/\.tool-output/[^`]+)`",
                       hygiene.post("mcp__tracker__search", [{"type": "text", "text": letter * 20000}])[0]["text"]).group(1)
             for letter in "AB"]

    assert paths[0] != paths[1]
    assert (hygiene.root / paths[0]).read_text().startswith("A")
    assert (hygiene.root / paths[1]).read_text().startswith("B")


def test_post_nothing_capped_by_default(hygiene, project):
    root = project()
    code, out, _ = output_hygiene("post", {"cwd": str(root), "tool_name": "mcp__tracker__x",
                                           "tool_response": [{"type": "text", "text": LONG}]}, root, hygiene.env)

    assert (code, out.strip()) == (0, "")


# -- contract -----------------------------------------------------------------------------------------------

def test_no_config_is_silent_zero(hygiene, bare_dir):
    folder = bare_dir.resolve()
    write(folder / BIG, hygiene.big)
    result = output_hygiene("pre", {"cwd": str(folder), "tool_name": "Read", "tool_input": {"file_path": str(folder / BIG)}},
                            folder, hygiene.env)

    assert result == (0, "", "")


def test_bad_config_is_loud(hygiene):
    write(hygiene.root / "quality-runner.toml", "not = = toml")
    code, _, err = hygiene.run("pre", hygiene.payload("Read", {"file_path": "x"}))

    assert code == 3
    assert "config" in err


def test_unreadable_payload_is_error_not_pass(hygiene):
    code, _, err = hygiene.run("pre", "{not json")

    assert code == 1
    assert "not a JSON" in err


def test_help_and_usage(hygiene):
    code, out, _ = output_hygiene("--help", "", hygiene.root)

    assert code == 0
    assert "exit codes" in out
    assert output_hygiene("bogus", "{}", hygiene.root)[0] == 64


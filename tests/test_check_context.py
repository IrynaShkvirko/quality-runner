"""check-context.py: the Phase 1 Step 0 context file and the secrets scan."""
import json

import pytest
from fixtures.context import CONFIG, GOOD, same_items
from helpers import data_text, replaced

GITHUB_ROW = "| github | connected | get_me → qa-bot |"
BLOCKED_LINK = "| PROJ-12 | PROJ-9 | is blocked by | not-accessible: 403 Forbidden |\n"
PR_LINK = "| PROJ-12 | acme/orders#41 | pull request | CTX-3 |\n"
DESIGN = data_text("check-context/design-item.md")
DESIGN_LINK = "| PROJ-12 | https://www.figma.com/design/abc/Orders?node-id=12-34 | design (in description) | CTX-4 |\n"
DIGEST_LINE = "- **Digest:** sha256:0123456789abcdef\n"


def with_design(extra_links=""):
    return replaced(GOOD, (PR_LINK, PR_LINK + DESIGN_LINK + extra_links)) + DESIGN


# --- check ---------------------------------------------------------------------------------------------------

def test_good_file_passes_and_counts(context_project):
    code, out, err = context_project.check(GOOD)
    result = json.loads(out)

    assert code == 0, err
    assert (result["items"], result["complete"], result["truncated"], result["not_accessible"]) == (3, 2, 1, 0)
    assert "truncated 1" in err


def test_gaps_line_names_every_gap(context_project):
    code, out, err = context_project.check(
        replaced(GOOD, (GITHUB_ROW, "| github | failed | 401 · fallback: none · no pull requests read |"))
    )
    line = json.loads(out)["gaps_line"]

    assert code == 0, err
    assert line == (
        "Context gaps: github failed (401 · fallback: none · no pull requests read) · "
        "CTX-3 truncated (pr acme/orders#41: review comments 1-50 of 74) · "
        'PROJ-9 not-accessible (linked from PROJ-12 as "is blocked by": 403 Forbidden)'
    )
    assert line in err


def test_no_gaps_says_none(context_project):
    text = replaced(
        GOOD,
        (BLOCKED_LINK, ""),
        ("- **Links:** 3", "- **Links:** 2"),
        ("- **Status:** truncated\n- **Truncated:** review comments 1-50 of 74\n", "- **Status:** complete\n"),
        ("review_comments: 50 of 74", "review_comments: 74 of 74"),
    )
    code, out, err = context_project.check(text)

    assert code == 0, err
    assert json.loads(out)["gaps_line"] == "Context gaps: none"


@pytest.mark.parametrize(
    ("old", "new", "problem"),
    [
        ("not-accessible: 403 Forbidden", "", "PROJ-9 has no item and no stated reason"),
        ("| parent | CTX-2 |", "| parent | CTX-7 |", "CTX-7, which is not an item"),
        (BLOCKED_LINK, "", "reports 3 link(s) for PROJ-12, the Links table has 2"),
        ("- **Truncated:** review comments 1-50 of 74\n", "", "CTX-3: status truncated without **Truncated:**"),
        (
            "- **Status:** complete\n- **Fields:** Description: read · Comments: 0 of 0",
            "- **Status:** not-accessible",
            "CTX-2: status not-accessible without **Error:**",
        ),
        (" · commits: 2 of 2", "", "**Parts:** does not account for commits"),
        (GITHUB_ROW, "| github | failed | 401 Bad credentials |", "github failed without a `fallback:`"),
        (GITHUB_ROW + "\n", "", "no row for `github`"),
        ("> Orders: editing.", "> " + "x" * 300, "excerpt 300 characters > context.excerpt_chars = 200"),
        ("> Adds the rename", "> @@ -1,3 +1,4 @@\n> Adds the rename", "diff hunk"),
        (" · head 1a2b3c4", "", "CTX-3: **Updated:** of a pull request needs `head <sha>`"),
        (DIGEST_LINE, "", "CTX-1: no **Digest:**"),
    ],
    ids=[
        "link-without-item-or-reason",
        "link-to-a-missing-item",
        "dropped-link-caught-by-the-count",
        "truncated-without-what",
        "not-accessible-without-error",
        "pr-part-not-accounted",
        "failed-without-fallback",
        "source-without-a-row",
        "excerpt-over-the-limit",
        "diff-hunk",
        "pr-without-head",
        "read-item-without-digest",
    ],
)
def test_a_broken_context_file_fails(context_project, old, new, problem):
    code, _, err = context_project.check(replaced(GOOD, (old, new)))

    assert code == 2
    assert problem in err


def test_failed_connection_with_a_fallback_passes(context_project):
    assert context_project.check(replaced(GOOD, (GITHUB_ROW, "| github | failed | 401 · fallback: none |")))[0] == 0


def test_token_shaped_text_fails_and_is_not_echoed(context_project):
    code, _, err = context_project.check(replaced(GOOD, ("qa-bot", "ghp_" + "a" * 36)))

    assert code == 2
    assert "token-shaped text" in err
    assert "ghp_" not in err


@pytest.mark.parametrize(
    ("args", "code"), [(["check", "--feature", "NOPE-1"], 4), (["check"], 64)], ids=["missing-file", "usage"]
)
def test_missing_file_and_usage(context_project, args, code):
    assert context_project.command(*args)[0] == code


@pytest.mark.parametrize(
    "digest",
    [
        "sha256:sha256:0123456789abcdef",
        "sha256:0123456789ABCDEF",
        "sha256:0123456789abcde",
        "sha256:0123456789abcdef0",
        "0123456789abcdef",
        "sha256:0123456789abcdef · stale",
    ],
)
def test_digest_must_be_one_value_as_the_digest_command_prints_it(context_project, digest):
    code, _, err = context_project.check(replaced(GOOD, (DIGEST_LINE, f"- **Digest:** {digest}\n")))

    assert code == 2, err
    assert "CTX-1: **Digest:**" in err
    assert "is not one value" in err


def test_freshness_log_decisions(context_project):
    log = (
        "\n## Freshness\n\n| Checked | Phase | Result | Decision |\n|---|---|---|---|\n"
        "| 2026-12-12T09:00Z | P3 | unchanged | unchanged |\n"
    )
    code, _, err = context_project.check(GOOD + replaced(log, ("| unchanged |\n", "| maybe later |\n")))

    assert context_project.check(GOOD + log)[0] == 0
    assert code == 2
    assert "decision `maybe later`" in err


# --- configured jira fields ----------------------------------------------------------------------------------


def test_a_new_configured_field_must_be_accounted_for(context_for):
    context = context_for(CONFIG + data_text("check-context/jira-fields.toml"))
    code, _, err = context.check(GOOD)
    accounted = replaced(
        GOOD,
        ("Comments: 3 of 3", "Comments: 3 of 3 · Acceptance criteria: empty"),
        ("Comments: 0 of 0", "Comments: 0 of 0 · Acceptance criteria: missing"),
    )

    assert code == 2
    assert "CTX-1: **Fields:** does not account for Acceptance criteria" in err
    assert context.check(accounted)[0] == 0


# --- a pull request as the entry -----------------------------------------------------------------------------

PR_ENTRY = replaced(
    GOOD, ("store: excerpt", "store: excerpt · entry: pr acme/orders#41 · ticket: none (human confirmed)")
)


def test_no_ticket_heads_the_gaps(context_project):
    code, out, err = context_project.check(PR_ENTRY)

    assert code == 0, err
    assert json.loads(out)["gaps_line"].startswith(
        "Context gaps: no ticket (human confirmed): Phase 2 has no source outside the code"
    )


@pytest.mark.parametrize(
    ("old", "new", "problem"),
    [
        ("entry: pr acme/orders#41", "entry: pr acme/orders#99", "started from acme/orders#99"),
        ("ticket: none (human confirmed)", "ticket: none", "`ticket: none` without the reason"),
    ],
    ids=["entry-is-not-an-item", "no-ticket-without-a-reason"],
)
def test_pr_entry_problems(context_project, old, new, problem):
    code, _, err = context_project.check(replaced(PR_ENTRY, (old, new)))

    assert code == 2
    assert problem in err


# --- digest and freshness ------------------------------------------------------------------------------------


def test_digest_ignores_whitespace_not_content(context_project):
    first, second, third = (context_project.root / name for name in ("a.txt", "b.txt", "c.txt"))
    first.write_text("Rename  an order.\n\nUnique per org. ")
    second.write_text("Rename an order. Unique per org.")
    third.write_text("Rename an order. Unique per shop.")

    assert context_project.digest(first) == context_project.digest(second)
    assert context_project.digest(first) != context_project.digest(third)
    assert context_project.digest(first).startswith("sha256:")


def test_unchanged(context_project):
    code, out, err = context_project.fresh(same_items())

    assert code == 0, err
    assert json.loads(out)["freshness_line"] == "Context freshness: unchanged since 2026-12-11T17:40Z"


def test_content_change_names_the_rules_that_cite_it(context_project):
    current = same_items(**{"CTX-1": {"digest": "sha256:aaaaaaaaaaaaaaaa", "links": 4}}) | {
        "new": [{"kind": "pr", "ref": "acme/orders#45"}]
    }
    code, out, err = context_project.fresh(current)
    line = json.loads(out)["freshness_line"]

    assert code == 2
    assert "CTX-1 content changed (rules R-ORD-3)" in line
    assert "CTX-1 links 3 → 4 (rules R-ORD-3)" in line
    assert "new pr acme/orders#45" in line
    assert "stop and ask the human" in err


def test_an_item_missing_from_the_observations_fails(context_project):
    current = same_items()
    del current["items"]["CTX-2"]
    code, _, err = context_project.fresh(current)

    assert code == 2
    assert "CTX-2: not in the current observations" in err


def test_an_item_named_unchecked_passes(context_project):
    current = same_items()
    del current["items"]["CTX-2"]
    code, out, err = context_project.fresh(current | {"not_checked": {"CTX-2": "403 Forbidden"}})

    assert code == 0, err
    assert "CTX-2 not checked (403 Forbidden)" in json.loads(out)["freshness_line"]


def test_accepted_change_is_known_not_new(context_project):
    text = replaced(
        GOOD,
        (DIGEST_LINE, DIGEST_LINE + "- **Accepted:** sha256:aaaaaaaaaaaaaaaa · 2026-12-12 · P3 · continue-snapshot\n"),
    )
    code, out, err = context_project.fresh(
        same_items(**{"CTX-1": {"digest": "sha256:aaaaaaaaaaaaaaaa", "links": 3}}), text=text
    )

    assert code == 0, err
    assert "CTX-1 content (known change, continuing on the snapshot)" in json.loads(out)["freshness_line"]


def test_moved_pr_head_lists_the_changed_files(context_project, orders_history):
    old, new = orders_history
    code, out, _ = context_project.fresh(
        same_items(**{"CTX-3": {"head": new}}), text=replaced(GOOD, ("head 1a2b3c4", f"head {old}"))
    )
    result = json.loads(out)

    assert code == 2
    assert f"CTX-3 new commits {old[:7]} → {new[:7]} (2 files)" in result["freshness_line"]
    assert sorted(result["files"]["CTX-3"]) == ["a.py", "b.py"]


def test_pr_head_that_is_not_a_commit_id_never_reaches_git(context_project, orders_history):
    victim = context_project.root / "victim.txt"
    victim.write_text("precious")
    code, _, err = context_project.fresh(
        same_items(**{"CTX-3": {"head": f"--output={victim}"}}),
        text=replaced(GOOD, ("head 1a2b3c4", f"head {orders_history[0]}")),
    )

    assert code == 2
    assert "CTX-3: the current `head` is not a commit id" in err
    assert victim.read_text() == "precious"  # `git diff --output=` would empty it


# --- designs -------------------------------------------------------------------------------------------------


def test_design_item_passes_and_its_link_does_not_count_as_a_jira_link(context_project):
    code, out, err = context_project.check(with_design())

    assert code == 0, err
    assert json.loads(out)["items"] == 4


def test_design_needs_design_line_and_digest(context_project):
    text = replaced(
        with_design(),
        ("- **Design:** texts: 6 · states: default, error · components: 3\n", ""),
        ("- **Digest:** sha256:00aa11bb22cc33dd\n", ""),
    )
    code, _, err = context_project.check(text)

    assert code == 2
    assert "CTX-4: no **Design:** line" in err
    assert "CTX-4: no **Digest:**" in err


def test_max_frames(context_project):
    second = replaced(DESIGN, ("CTX-4", "CTX-5"), ("node-id=12-34", "node-id=56-78"))
    second_link = replaced(DESIGN_LINK, ("CTX-4", "CTX-5"), ("node-id=12-34", "node-id=56-78"))
    code, _, err = context_project.check(with_design(second_link) + second)

    assert code == 2
    assert "2 designs read > context.figma.max_frames = 1" in err


def test_design_change_is_caught_by_freshness(context_project):
    current = {"items": same_items(**{"CTX-4": {"digest": "sha256:ffffffffffffffff"}})["items"]}
    code, out, _ = context_project.fresh(current, text=with_design(), note=False)

    assert code == 2
    assert "CTX-4 content changed" in json.loads(out)["freshness_line"]


# --- sources that are not configured -------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("old", "new", "problem"),
    [
        (GITHUB_ROW + "\n", "", "no row for `github` (write `not-configured · fallback: …`)"),
        ("| figma | connected | whoami → qa@acme.test |\n", "", "no row for `figma`"),
        (GITHUB_ROW, "| github | not-configured | |", "github not-configured without a `fallback:`"),
    ],
    ids=["github-without-a-row", "figma-without-a-row", "not-configured-without-fallback"],
)
def test_every_source_needs_a_row_even_when_not_configured(context_for, old, new, problem):
    code, _, err = context_for(replaced(CONFIG, ('read = "mcp:github"', 'read = "none"'))).check(
        replaced(GOOD, (old, new))
    )

    assert code == 2
    assert problem in err


def test_not_configured_with_a_fallback_is_a_gap(context_for):
    context = context_for(replaced(CONFIG, ('read = "mcp:github"', 'read = "none"')))
    code, out, err = context.check(
        replaced(GOOD, (GITHUB_ROW, "| github | not-configured | fallback: none · no pull requests read |"))
    )

    assert code == 0, err
    assert "github not-configured (fallback: none · no pull requests read)" in json.loads(out)["gaps_line"]


def test_links_store_keeps_no_text(context_for):
    code, _, err = context_for(replaced(CONFIG, ("excerpt_chars = 200", 'store = "links"'))).check(
        replaced(GOOD, ("store: excerpt", "store: links"))
    )

    assert code == 2
    assert "store = links keeps no quoted text" in err


# --- secrets -------------------------------------------------------------------------------------------------

TOKEN = "not-a-real-token-1234567890"


def mcp_config(authorization):
    return {
        "mcpServers": {
            "github": {
                "type": "http",
                "url": "https://api.githubcopilot.com/mcp/readonly",
                "headers": {"Authorization": authorization},
            }
        }
    }


def test_missing_env_var_is_named(secrets_project):
    code, _, err = secrets_project.command("secrets")

    assert code == 2
    assert "QR_TEST_PAT is not set" in err


def test_a_reference_to_the_env_var_passes(secrets_project):
    (secrets_project.root / ".mcp.json").write_text(json.dumps(mcp_config("Bearer ${QR_TEST_PAT}")), encoding="utf-8")
    code, _, err = secrets_project.command("secrets", env={"QR_TEST_PAT": TOKEN})

    assert code == 0, err


def test_a_literal_value_fails_and_is_not_printed(secrets_project):
    (secrets_project.root / ".mcp.json").write_text(json.dumps(mcp_config("Bearer " + TOKEN)), encoding="utf-8")
    code, _, err = secrets_project.command("secrets", env={"QR_TEST_PAT": TOKEN})

    assert code == 2
    assert "the value of QR_TEST_PAT is written here literally" in err
    assert "header Authorization is a literal value" in err
    assert TOKEN not in err


def test_token_in_a_run_journal(secrets_project):
    runs = secrets_project.root / "qa-work" / "quality-runner" / "runs"
    runs.mkdir(parents=True)
    (runs / "2026-12-11-orders-web.md").write_text("probe ok, token github_pat_" + "b" * 30 + "\n", encoding="utf-8")
    code, _, err = secrets_project.command("secrets", env={"QR_TEST_PAT": "x" * 20})

    assert code == 2
    assert "2026-12-11-orders-web.md:1: token-shaped text" in err

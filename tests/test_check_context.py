"""check-context.py: the Phase 1 Step 0 context file and the secrets scan."""
import json
import tempfile
import unittest

from helpers import make_project, run_script

SCRIPT = "check-context.py"
CTX = '''
[tracker]
read = "mcp:atlassian"

[context]
excerpt_chars = 200

[context.github]
read = "mcp:github"
repos = ["acme/orders"]

[context.figma]
read = "mcp:figma"
max_frames = 1
'''

GOOD = """# Context — PROJ-12

> feature: PROJ-12 · fetched: 2026-12-11T17:40Z · store: excerpt · link depth: 1

## Connections

| Source | Status | Detail |
|---|---|---|
| jira | connected | atlassianUserInfo → qa@acme.test |
| github | connected | get_me → qa-bot |
| figma | connected | whoami → qa@acme.test |

## Links

| From | Link | Relation | Item |
|---|---|---|---|
| PROJ-12 | PROJ-10 | parent | CTX-2 |
| PROJ-12 | PROJ-9 | is blocked by | not-accessible: 403 Forbidden |
| PROJ-12 | acme/orders#41 | pull request | CTX-3 |

## Items

### CTX-1 · ticket · PROJ-12
- **Source:** https://acme.atlassian.net/browse/PROJ-12
- **Depth:** 0
- **Updated:** 2026-12-10T09:12Z · **Fetched:** 2026-12-11T17:40Z
- **Status:** complete
- **Fields:** Description: read · Comments: 3 of 3
- **Digest:** sha256:0123456789abcdef
- **Links:** 3

> A manager can rename an order. The name is unique per organization.

### CTX-2 · parent · PROJ-10
- **Source:** https://acme.atlassian.net/browse/PROJ-10
- **Depth:** 1
- **Updated:** 2026-11-02T10:00Z · **Fetched:** 2026-12-11T17:40Z
- **Status:** complete
- **Fields:** Description: read · Comments: 0 of 0
- **Digest:** sha256:fedcba9876543210

> Orders: editing.

### CTX-3 · pr · acme/orders#41
- **Source:** https://github.com/acme/orders/pull/41
- **Depth:** 1
- **Updated:** 2026-10-15T11:05Z · head 1a2b3c4 · **Fetched:** 2026-12-11T17:41Z
- **Status:** truncated
- **Truncated:** review comments 1-50 of 74
- **Parts:** description: read · comments: 2 of 2 · reviews: 1 of 1 · review_comments: 50 of 74 · commits: 2 of 2 · files: 5 of 5 · diff: file list only

> Adds the rename endpoint and the button.
"""


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = make_project(self.tmp.name, self.toml())
        self.ctx = self.root / "qa-work" / "context" / "PROJ-12.md"
        self.ctx.parent.mkdir(parents=True)

    def toml(self):
        return CTX

    def check(self, text, *extra):
        self.ctx.write_text(text, encoding="utf-8")
        return run_script(SCRIPT, ["check", "--feature", "PROJ-12", *extra], cwd=self.root)


class Check(Base):
    def test_good_file_passes_and_counts(self):
        code, out, err = self.check(GOOD)
        self.assertEqual(code, 0, err)
        result = json.loads(out)
        self.assertEqual((result["items"], result["complete"], result["truncated"], result["not_accessible"]), (3, 2, 1, 0))
        self.assertIn("truncated 1", err)

    def test_gaps_line_names_every_gap(self):
        code, out, err = self.check(GOOD.replace("| github | connected | get_me → qa-bot |",
                                                 "| github | failed | 401 · fallback: none · no pull requests read |"))
        self.assertEqual(code, 0, err)
        line = json.loads(out)["gaps_line"]
        self.assertEqual(line, "Context gaps: github failed (401 · fallback: none · no pull requests read) · "
                               "CTX-3 truncated (pr acme/orders#41: review comments 1-50 of 74) · "
                               "PROJ-9 not-accessible (linked from PROJ-12 as \"is blocked by\": 403 Forbidden)")
        self.assertIn(line, err)

    def test_no_gaps_says_none(self):
        text = (GOOD.replace("| PROJ-12 | PROJ-9 | is blocked by | not-accessible: 403 Forbidden |\n", "")
                    .replace("- **Links:** 3", "- **Links:** 2")
                    .replace("- **Status:** truncated\n- **Truncated:** review comments 1-50 of 74\n", "- **Status:** complete\n")
                    .replace("review_comments: 50 of 74", "review_comments: 74 of 74"))
        code, out, err = self.check(text)
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out)["gaps_line"], "Context gaps: none")

    def test_link_without_item_or_reason(self):
        code, _, err = self.check(GOOD.replace("not-accessible: 403 Forbidden", ""))
        self.assertEqual(code, 2)
        self.assertIn("PROJ-9 has no item and no stated reason", err)

    def test_link_to_missing_item(self):
        code, _, err = self.check(GOOD.replace("| parent | CTX-2 |", "| parent | CTX-7 |"))
        self.assertEqual(code, 2)
        self.assertIn("CTX-7, which is not an item", err)

    def test_dropped_link_is_caught_by_the_count(self):
        text = GOOD.replace("| PROJ-12 | PROJ-9 | is blocked by | not-accessible: 403 Forbidden |\n", "")
        code, _, err = self.check(text)
        self.assertEqual(code, 2)
        self.assertIn("reports 3 link(s) for PROJ-12, the Links table has 2", err)

    def test_truncated_needs_what_was_cut(self):
        code, _, err = self.check(GOOD.replace("- **Truncated:** review comments 1-50 of 74\n", ""))
        self.assertEqual(code, 2)
        self.assertIn("CTX-3: status truncated without **Truncated:**", err)

    def test_not_accessible_needs_error(self):
        text = GOOD.replace("- **Status:** complete\n- **Fields:** Description: read · Comments: 0 of 0",
                            "- **Status:** not-accessible")
        code, _, err = self.check(text)
        self.assertEqual(code, 2)
        self.assertIn("CTX-2: status not-accessible without **Error:**", err)

    def test_pr_part_not_accounted(self):
        code, _, err = self.check(GOOD.replace(" · commits: 2 of 2", ""))
        self.assertEqual(code, 2)
        self.assertIn("**Parts:** does not account for commits", err)

    def test_connection_failed_needs_fallback_and_every_source_needs_a_row(self):
        text = GOOD.replace("| github | connected | get_me → qa-bot |", "| github | failed | 401 Bad credentials |")
        code, _, err = self.check(text)
        self.assertEqual(code, 2)
        self.assertIn("github failed without a `fallback:`", err)
        code, _, err = self.check(GOOD.replace("| github | connected | get_me → qa-bot |\n", ""))
        self.assertEqual(code, 2)
        self.assertIn("no row for `github`", err)
        ok = GOOD.replace("| github | connected | get_me → qa-bot |", "| github | failed | 401 · fallback: none |")
        self.assertEqual(self.check(ok)[0], 0)

    def test_excerpt_limit_diff_hunk_and_token(self):
        code, _, err = self.check(GOOD.replace("> Orders: editing.", "> " + "x" * 300))
        self.assertEqual(code, 2)
        self.assertIn("excerpt 300 characters > context.excerpt_chars = 200", err)
        code, _, err = self.check(GOOD.replace("> Adds the rename", "> @@ -1,3 +1,4 @@\n> Adds the rename"))
        self.assertEqual(code, 2)
        self.assertIn("diff hunk", err)
        code, _, err = self.check(GOOD.replace("qa-bot", "ghp_" + "a" * 36))
        self.assertEqual(code, 2)
        self.assertIn("token-shaped text", err)
        self.assertNotIn("ghp_", err)

    def test_missing_file_and_usage(self):
        code, _, _ = run_script(SCRIPT, ["check", "--feature", "NOPE-1"], cwd=self.root)
        self.assertEqual(code, 4)
        code, _, _ = run_script(SCRIPT, ["check"], cwd=self.root)
        self.assertEqual(code, 64)


class Fields(Base):
    def toml(self):
        return CTX + '''
[[context.jira.fields]]
name = "Description"
id = "description"

[[context.jira.fields]]
name = "Comments"
id = "comment"

[[context.jira.fields]]
name = "Acceptance criteria"
id = "customfield_10042"
'''

    def test_a_new_configured_field_must_be_accounted_for(self):
        code, _, err = self.check(GOOD)
        self.assertEqual(code, 2)
        self.assertIn("CTX-1: **Fields:** does not account for Acceptance criteria", err)
        text = GOOD.replace("Comments: 3 of 3", "Comments: 3 of 3 · Acceptance criteria: empty") \
                   .replace("Comments: 0 of 0", "Comments: 0 of 0 · Acceptance criteria: missing")
        self.assertEqual(self.check(text)[0], 0)


class PrEntry(Base):
    def test_pr_entry_must_be_an_item_and_no_ticket_heads_the_gaps(self):
        text = GOOD.replace("store: excerpt", "store: excerpt · entry: pr acme/orders#41 · ticket: none (human confirmed)")
        code, out, err = self.check(text)
        self.assertEqual(code, 0, err)
        self.assertTrue(json.loads(out)["gaps_line"].startswith("Context gaps: no ticket (human confirmed): Phase 2 "
                                                                "has no source outside the code"))
        code, _, err = self.check(text.replace("entry: pr acme/orders#41", "entry: pr acme/orders#99"))
        self.assertEqual(code, 2)
        self.assertIn("started from acme/orders#99", err)
        code, _, err = self.check(text.replace("ticket: none (human confirmed)", "ticket: none"))
        self.assertEqual(code, 2)
        self.assertIn("`ticket: none` without the reason", err)

    def test_pr_item_needs_its_head_commit(self):
        code, _, err = self.check(GOOD.replace(" · head 1a2b3c4", ""))
        self.assertEqual(code, 2)
        self.assertIn("CTX-3: **Updated:** of a pull request needs `head <sha>`", err)


class Freshness(Base):
    NOTE = "## 3. Define\n\n#### R-ORD-3 Name unique per org\n- oracle: corroborated — CTX-1 (ticket)\n\n" \
           "#### R-ORD-4 Viewer cannot rename\n- oracle: code-only\n"

    def fresh(self, current, *extra, text=GOOD):
        self.ctx.write_text(text, encoding="utf-8")
        cur = self.root / "current.json"
        cur.write_text(json.dumps(current), encoding="utf-8")
        note = self.root / "note.md"
        note.write_text(self.NOTE, encoding="utf-8")
        return run_script(SCRIPT, ["fresh", "--feature", "PROJ-12", "--current", str(cur), "--note", str(note), *extra],
                          cwd=self.root)

    def same(self, **over):
        items = {"CTX-1": {"digest": "sha256:0123456789abcdef", "links": 3},
                 "CTX-2": {"digest": "sha256:fedcba9876543210"}, "CTX-3": {"head": "1a2b3c4"}}
        items.update(over)
        return {"checked": "2026-12-12T09:00Z", "phase": "P3", "items": items}

    def test_digest_ignores_whitespace_not_content(self):
        first, second, third = (self.root / name for name in ("a.txt", "b.txt", "c.txt"))
        first.write_text("Rename  an order.\n\nUnique per org. "); second.write_text("Rename an order. Unique per org.")
        third.write_text("Rename an order. Unique per shop.")
        result = lambda *files: json.loads(run_script(SCRIPT, ["digest", *sum([["--file", str(item)] for item in files], [])], cwd=self.root)[1])["digest"]
        self.assertEqual(result(first), result(second))
        self.assertNotEqual(result(first), result(third))
        self.assertTrue(result(first).startswith("sha256:"))

    def test_read_issue_item_needs_a_digest(self):
        code, _, err = self.check(GOOD.replace("- **Digest:** sha256:0123456789abcdef\n", ""))
        self.assertEqual(code, 2)
        self.assertIn("CTX-1: no **Digest:**", err)

    def test_digest_must_be_one_value_as_the_digest_command_prints_it(self):
        good = "- **Digest:** sha256:0123456789abcdef\n"
        for bad in ("sha256:sha256:0123456789abcdef", "sha256:0123456789ABCDEF", "sha256:0123456789abcde",
                    "sha256:0123456789abcdef0", "0123456789abcdef", "sha256:0123456789abcdef · stale"):
            with self.subTest(digest=bad):
                code, _, err = self.check(GOOD.replace(good, f"- **Digest:** {bad}\n"))
                self.assertEqual(code, 2, err)
                self.assertIn("CTX-1: **Digest:**", err)
                self.assertIn("is not one value", err)

    def test_unchanged(self):
        code, out, err = self.fresh(self.same())
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out)["freshness_line"], "Context freshness: unchanged since 2026-12-11T17:40Z")

    def test_content_change_names_the_rules_that_cite_it(self):
        code, out, err = self.fresh(self.same(**{"CTX-1": {"digest": "sha256:aaaaaaaaaaaaaaaa", "links": 4}},
                                              ) | {"new": [{"kind": "pr", "ref": "acme/orders#45"}]})
        self.assertEqual(code, 2)
        line = json.loads(out)["freshness_line"]
        self.assertIn("CTX-1 content changed (rules R-ORD-3)", line)
        self.assertIn("CTX-1 links 3 → 4 (rules R-ORD-3)", line)
        self.assertIn("new pr acme/orders#45", line)
        self.assertIn("stop and ask the human", err)

    def test_every_read_item_is_checked_or_named_unchecked(self):
        cur = self.same(); del cur["items"]["CTX-2"]
        code, _, err = self.fresh(cur)
        self.assertEqual(code, 2)
        self.assertIn("CTX-2: not in the current observations", err)
        cur["not_checked"] = {"CTX-2": "403 Forbidden"}
        code, out, err = self.fresh(cur)
        self.assertEqual(code, 0, err)
        self.assertIn("CTX-2 not checked (403 Forbidden)", json.loads(out)["freshness_line"])

    def test_accepted_change_is_known_not_new(self):
        text = GOOD.replace("- **Digest:** sha256:0123456789abcdef\n",
                            "- **Digest:** sha256:0123456789abcdef\n- **Accepted:** sha256:aaaaaaaaaaaaaaaa · 2026-12-12 · P3 · continue-snapshot\n")
        code, out, err = self.fresh(self.same(**{"CTX-1": {"digest": "sha256:aaaaaaaaaaaaaaaa", "links": 3}}), text=text)
        self.assertEqual(code, 0, err)
        self.assertIn("CTX-1 content (known change, continuing on the snapshot)", json.loads(out)["freshness_line"])

    def test_moved_pr_head_lists_the_changed_files(self):
        import subprocess
        repo = self.root / "orders"
        repo.mkdir()
        git = lambda *git_args: subprocess.run(["git", "-C", str(repo), "-c", "user.email=t@t", "-c", "user.name=t", *git_args],
                                      check=True, capture_output=True, text=True).stdout.strip()
        git("init", "-q"); git("remote", "add", "origin", "https://github.com/acme/orders.git")
        (repo / "a.py").write_text("1"); git("add", "-A"); git("commit", "-q", "-m", "one"); old = git("rev-parse", "HEAD")
        (repo / "a.py").write_text("2"); (repo / "b.py").write_text("x"); git("add", "-A"); git("commit", "-q", "-m", "two")
        new = git("rev-parse", "HEAD")
        cfg = self.root / "quality-runner.toml"
        cfg.write_text(cfg.read_text() + '\n[[repos.list]]\nname = "orders"\npath = "./orders"\nrole = "backend"\n')
        text = GOOD.replace("head 1a2b3c4", f"head {old}")
        code, out, err = self.fresh(self.same(**{"CTX-3": {"head": new}}), text=text)
        self.assertEqual(code, 2)
        result = json.loads(out)
        self.assertIn(f"CTX-3 new commits {old[:7]} → {new[:7]} (2 files)", result["freshness_line"])
        self.assertEqual(sorted(result["files"]["CTX-3"]), ["a.py", "b.py"])

    def test_pr_head_that_is_not_a_commit_id_never_reaches_git(self):
        import subprocess
        repo = self.root / "orders"
        repo.mkdir()
        git = lambda *git_args: subprocess.run(["git", "-C", str(repo), "-c", "user.email=t@t", "-c", "user.name=t", *git_args],
                                      check=True, capture_output=True, text=True).stdout.strip()
        git("init", "-q"); git("remote", "add", "origin", "https://github.com/acme/orders.git")
        git("commit", "-q", "--allow-empty", "-m", "one"); old = git("rev-parse", "HEAD")
        cfg = self.root / "quality-runner.toml"
        cfg.write_text(cfg.read_text() + '\n[[repos.list]]\nname = "orders"\npath = "./orders"\nrole = "backend"\n')
        victim = self.root / "victim.txt"
        victim.write_text("precious")
        code, _, err = self.fresh(self.same(**{"CTX-3": {"head": f"--output={victim}"}}),
                                  text=GOOD.replace("head 1a2b3c4", f"head {old}"))
        self.assertEqual(code, 2)
        self.assertIn("CTX-3: the current `head` is not a commit id", err)
        self.assertEqual(victim.read_text(), "precious")                 # `git diff --output=` would empty it

    def test_freshness_log_decisions(self):
        log = "\n## Freshness\n\n| Checked | Phase | Result | Decision |\n|---|---|---|---|\n" \
              "| 2026-12-12T09:00Z | P3 | unchanged | unchanged |\n"
        self.assertEqual(self.check(GOOD + log)[0], 0)
        code, _, err = self.check(GOOD + log.replace("| unchanged |\n", "| maybe later |\n"))
        self.assertEqual(code, 2)
        self.assertIn("decision `maybe later`", err)


class Designs(Base):
    DESIGN = """
### CTX-4 · design · Orders — Rename dialog
- **Source:** https://www.figma.com/design/abc/Orders?node-id=12-34
- **Depth:** 1
- **Updated:** 2026-12-01T10:00Z · **Fetched:** 2026-12-11T17:42Z
- **Status:** complete
- **Design:** texts: 6 · states: default, error · components: 3
- **Digest:** sha256:00aa11bb22cc33dd

> Rename order · New name · Save · Cancel · "This name is already used"
"""
    ROW = "| PROJ-12 | https://www.figma.com/design/abc/Orders?node-id=12-34 | design (in description) | CTX-4 |\n"

    def with_design(self, extra=""):
        return GOOD.replace("| PROJ-12 | acme/orders#41 | pull request | CTX-3 |\n",
                            "| PROJ-12 | acme/orders#41 | pull request | CTX-3 |\n" + self.ROW + extra) + self.DESIGN

    def test_design_item_passes_and_its_link_does_not_count_as_a_jira_link(self):
        code, out, err = self.check(self.with_design())
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out)["items"], 4)

    def test_design_needs_design_line_and_digest(self):
        code, _, err = self.check(self.with_design().replace("- **Design:** texts: 6 · states: default, error · components: 3\n", "")
                                  .replace("- **Digest:** sha256:00aa11bb22cc33dd\n", ""))
        self.assertEqual(code, 2)
        self.assertIn("CTX-4: no **Design:** line", err)
        self.assertIn("CTX-4: no **Digest:**", err)

    def test_max_frames(self):
        second = self.DESIGN.replace("CTX-4", "CTX-5").replace("node-id=12-34", "node-id=56-78")
        row2 = self.ROW.replace("CTX-4", "CTX-5").replace("node-id=12-34", "node-id=56-78")
        code, _, err = self.check(self.with_design(row2) + second)
        self.assertEqual(code, 2)
        self.assertIn("2 designs read > context.figma.max_frames = 1", err)

    def test_design_change_is_caught_by_freshness(self):
        self.ctx.write_text(self.with_design(), encoding="utf-8")
        cur = self.root / "current.json"
        cur.write_text(json.dumps({"items": {"CTX-1": {"digest": "sha256:0123456789abcdef", "links": 3},
                                             "CTX-2": {"digest": "sha256:fedcba9876543210"}, "CTX-3": {"head": "1a2b3c4"},
                                             "CTX-4": {"digest": "sha256:ffffffffffffffff"}}}), encoding="utf-8")
        code, out, err = run_script(SCRIPT, ["fresh", "--feature", "PROJ-12", "--current", str(cur)], cwd=self.root)
        self.assertEqual(code, 2)
        self.assertIn("CTX-4 content changed", json.loads(out)["freshness_line"])


class GithubNotConfigured(Base):
    def toml(self):
        return CTX.replace('read = "mcp:github"', 'read = "none"')

    def test_every_source_needs_a_row_even_when_not_configured(self):
        code, _, err = self.check(GOOD.replace("| github | connected | get_me → qa-bot |\n", ""))
        self.assertEqual(code, 2)
        self.assertIn("no row for `github` (write `not-configured · fallback: …`)", err)
        code, _, err = self.check(GOOD.replace("| figma | connected | whoami → qa@acme.test |\n", ""))
        self.assertEqual(code, 2)
        self.assertIn("no row for `figma`", err)
        code, _, err = self.check(GOOD.replace("| github | connected | get_me → qa-bot |", "| github | not-configured | |"))
        self.assertEqual(code, 2)
        self.assertIn("github not-configured without a `fallback:`", err)
        code, out, err = self.check(GOOD.replace("| github | connected | get_me → qa-bot |",
                                                 "| github | not-configured | fallback: none · no pull requests read |"))
        self.assertEqual(code, 0, err)
        self.assertIn("github not-configured (fallback: none · no pull requests read)", json.loads(out)["gaps_line"])


class LinksStore(Base):
    def toml(self):
        return CTX.replace("excerpt_chars = 200", 'store = "links"')

    def test_links_store_keeps_no_text(self):
        code, _, err = self.check(GOOD.replace("store: excerpt", "store: links"))
        self.assertEqual(code, 2)
        self.assertIn("store = links keeps no quoted text", err)


class Secrets(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = make_project(self.tmp.name, '\n[context]\nsecret_env = ["QR_TEST_PAT"]\n')

    def secrets(self, env=None):
        return run_script(SCRIPT, ["secrets"], cwd=self.root, env=env or {})

    def test_missing_env_var_is_named(self):
        code, _, err = self.secrets()
        self.assertEqual(code, 2)
        self.assertIn("QR_TEST_PAT is not set", err)

    def test_reference_passes_literal_fails_and_value_is_not_printed(self):
        token = "not-a-real-token-1234567890"
        mcp = {"mcpServers": {"github": {"type": "http", "url": "https://api.githubcopilot.com/mcp/readonly",
                                         "headers": {"Authorization": "Bearer ${QR_TEST_PAT}"}}}}
        (self.root / ".mcp.json").write_text(json.dumps(mcp), encoding="utf-8")
        code, _, err = self.secrets({"QR_TEST_PAT": token})
        self.assertEqual(code, 0, err)
        mcp["mcpServers"]["github"]["headers"]["Authorization"] = "Bearer " + token
        (self.root / ".mcp.json").write_text(json.dumps(mcp), encoding="utf-8")
        code, _, err = self.secrets({"QR_TEST_PAT": token})
        self.assertEqual(code, 2)
        self.assertIn("the value of QR_TEST_PAT is written here literally", err)
        self.assertIn("header Authorization is a literal value", err)
        self.assertNotIn(token, err)

    def test_token_in_a_run_journal(self):
        runs = self.root / "qa-work" / "quality-runner" / "runs"
        runs.mkdir(parents=True)
        (runs / "2026-12-11-orders-web.md").write_text("probe ok, token github_pat_" + "b" * 30 + "\n", encoding="utf-8")
        code, _, err = self.secrets({"QR_TEST_PAT": "x" * 20})
        self.assertEqual(code, 2)
        self.assertIn("2026-12-11-orders-web.md:1: token-shaped text", err)


if __name__ == "__main__":
    unittest.main()

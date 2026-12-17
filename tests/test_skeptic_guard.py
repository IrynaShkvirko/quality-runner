import json
import tempfile
import unittest
from pathlib import Path

from helpers import make_project, run_script, write

EXTRA = """
[guards]
skeptic_zones_web = ["app/web", "packages", "server/src", "server/migrations"]
skeptic_zones_mobile = ["app/mobile", "packages", "server/src", "server/migrations"]
skeptic_open_prefixes = ["app/web/src/legacy", "app/web/src/ui"]
skeptic_open_substrings = ["_init/"]
skeptic_component_dir_patterns = ['app/web/src/components/[^/]+/[^/]+']
skeptic_mcp_allow = ['^mcp__tracker__(get|search)']
"""

NOTE = """# Note

## 2. Code map
- Modal: `app/web/src/components/orders/report/Modal.tsx:12`
- API: `OrdersApi.ts:40` · server: `helpers/orderReport.js:5-9`
- Legacy: `app/web/src/legacy/old/index.js:3` · generic name: `index.tsx:3`
- Reference from the task: `components/orders/other/Confirm.tsx:2`
- Migration of the feature: `migrations/2_feature/up.sql:7` · initial: `migrations/1_init/up.sql:9`
- Conventions the rules lean on: `components/orders/conv/Conv.tsx:3`

## 3. Define

### Purpose (feature purpose)
- What/who/why: customer machines.
- Consumers: table, card.
- Edges (FK): asset -> CASCADE (`up.sql:12`)

### Rules
#### R-X-01  Uniqueness
- statement:   The number is unique per org.
- evidence:    -> note §2 (up.sql:1974 UNIQUE(name) without org_id)
- oracle:      corroborated — DI-05 (confirmed): "per-org"; convention `components/orders/conv/Conv.tsx:3`
- consequence: org B cannot create the number [compliance]
- risk:        L4xI4=16 -> High
- ↯ oracle≠is: oracle=per-org; is=global -> flag
- edges:       Edge Case #1 — same name
               Given: company A has a maker.
               When:  B creates.
               Then:  created.
- questions:   —

#### R-X-02  Deletion
- **statement:** Deletion keeps history,
  even for deleted products.
- **evidence:** `server/src/handler.ts:120-145`
- **oracle:** candidate — DI-03
- **consequence:** history lost [data]
- **edges:**
  - [cascade] Given a deleted product; When deleted; Then it stays.

### Lifecycle
#### Transitions
| From | To | Guard | Risk·Coverage |
|---|---|---|---|
| open | closed | `server/src/x.ts:12` status checked | RISK-HIGH-77 TC-1 |

Drafter open question: DRAFTER-PROSE-999 probably a bug

## 4. Flows
- not for the skeptic
"""

TREE = ["app/web/src/components/orders/report/Modal.tsx", "app/web/src/components/orders/report/Other.tsx",
        "app/web/src/components/orders/other/Confirm.tsx", "app/web/src/components/orders/sibling/S.tsx",
        "app/web/src/components/orders/conv/Conv.tsx", "app/web/src/legacy/old/index.js",
        "app/web/src/ui/x/index.tsx", "app/web/src/a/index.tsx", "app/web/src/b/index.tsx",
        "app/web/src/c/index.tsx", "packages/api/src/index.tsx", "packages/api/src/OrdersApi.ts",
        "packages/api/src/PartsApi.ts", "server/src/helpers/orderReport.js", "server/src/routes/a.ts",
        "server/src/handler.ts", "server/migrations/1_init/up.sql", "server/migrations/2_feature/up.sql",
        "docs/api/llms.txt", "app/mobile/src/a.tsx"]


def tool_event(kind, inp, cwd, name=None, actor="rules-skeptic"):
    return {"kind": "tool.before", "session_id": "s", "cwd": str(cwd), "actor": actor,
            "tool": {"name": name or kind, "kind": kind, "input": inp}}


class Skeptic(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.root = make_project(Path(self._td.name).resolve(), EXTRA)
        self.state = Path(self._td.name).resolve() / "state"
        self.env = {"QA_SKEPTIC_DIR": str(self.state)}
        for rel_path in TREE:
            write(self.root / rel_path, "x\n")
        self.note = write(self.root / "qa-work/feature-notes/orders/x.md", NOTE)
        write(self.root / "qa-work/feature-notes/orders/y.md", "# y\n")
        write(self.root / "qa-work/feature-notes/customers/c.md", "# c\n")
        write(self.root / "qa-work/quality-runner/runs/2026-10-26-x-web.md", "journal\n")
        write(self.root / "qa-work/quality-runner/runs/README.md", "readme\n")
        write(self.root / "qa-work/reference/domain-invariants.md", "inv\n")

    def tearDown(self):
        self._td.cleanup()

    def arm(self, *args):
        return run_script("skeptic-guard.py", ["arm", "qa-work/feature-notes/orders/x.md", *args], cwd=self.root,
                          env=self.env)

    def hook(self, kind, inp, **kwargs):
        code, out, err = run_script("skeptic-guard.py", ["hook"], stdin=tool_event(kind, inp, self.root, **kwargs), cwd=self.root,
                                 env=self.env)
        return "deny" if code == 2 else "allow" if code == 0 else f"exit{code}"

    def test_arm_packet_keeps_only_audit_material(self):
        code, out, err = self.arm()
        self.assertEqual(code, 0, err)
        info = json.loads(out)
        self.assertEqual(info["rules"], 2)
        packet = Path(info["packet"]).read_text()
        self.assertTrue(packet.lstrip().startswith("# Role"), packet[:80])     # role text first
        self.assertIn("Phase 2 skeptic", packet)
        packet = packet[packet.index("### Purpose"):]      # skip the header sentence
        for must in ("statement:", "oracle:", "consequence:", "What/who/why", "R-X-01", "R-X-02",
                     "[code citation removed]", "**statement:** Deletion", "even for deleted", "**consequence:** history"):
            self.assertIn(must, packet)
        for never in ("evidence", "↯", "up.sql:1974", "edges", "Edge Case", "risk:", "questions", "handler.ts",
                      "DRAFTER-PROSE-999", "not for the skeptic", "[cascade]", "RISK-HIGH-77", "Risk·Coverage"):
            self.assertNotIn(never, packet)

    def test_decisions_after_arm(self):
        self.arm()
        WEB = "app/web/src/"
        cases = [
            ("read", {"path": "qa-work/feature-notes/orders/x.md"}, "deny"),
            ("read", {"path": "qa-work/feature-notes/orders/../orders/x.md"}, "deny"),
            ("read", {"path": "QA-WORK/feature-notes/Orders/X.md"}, "deny"),
            ("read", {"path": "qa-work/feature-notes/orders/y.md"}, "allow"),
            ("read", {"path": "qa-work/feature-notes/customers/c.md"}, "allow"),
            ("read", {"path": "qa-work/quality-runner/runs/2026-10-26-x-web.md"}, "deny"),
            ("read", {"path": "qa-work/quality-runner/runs/README.md"}, "allow"),
            ("read", {"path": WEB + "components/orders/report/Modal.tsx"}, "deny"),
            ("read", {"path": WEB + "components/orders/report/Other.tsx"}, "deny"),     # whole component dir
            ("read", {"path": WEB + "components/orders/other/Confirm.tsx"}, "deny"),
            ("read", {"path": WEB + "components/orders/sibling/S.tsx"}, "allow"),
            ("read", {"path": WEB + "components/orders/conv/Conv.tsx"}, "allow"),       # oracle citation
            ("read", {"path": WEB + "legacy/old/index.js"}, "allow"),
            ("read", {"path": WEB + "ui/x/index.tsx"}, "allow"),
            ("read", {"path": WEB + "a/index.tsx"}, "allow"),                            # generic name, not a marker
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
            ("write", {"path": "a"}, "deny"), ("edit", {}, "deny"), ("spawn", {}, "deny"),
            ("web", {"url": "https://example.com"}, "allow"),
            ("web", {"url": "file:///etc/hosts"}, "deny"),
            ("other", {}, "deny"),
        ]
        for kind, inp, want in cases:
            self.assertEqual(self.hook(kind, inp), want, (kind, inp))
        self.assertEqual(self.hook("mcp", {}, name="mcp__tracker__get_task"), "allow")
        self.assertEqual(self.hook("mcp", {}, name="mcp__tracker__create_task"), "deny")
        self.assertEqual(self.hook("mcp", {}, name="mcp__browser__navigate"), "deny")
        self.assertEqual(self.hook("other", {}, name="ToolSearch"), "allow")

    def test_other_actors_not_touched(self):
        self.arm()
        for actor in ("main", "Explore", "live-verifier"):
            self.assertEqual(self.hook("read", {"path": "qa-work/feature-notes/orders/x.md"}, actor=actor), "allow")
            self.assertEqual(self.hook("shell", {"command": "ls"}, actor=actor), "allow")

    def test_not_armed_denies(self):
        self.assertEqual(self.hook("read", {"path": "docs/api/llms.txt"}), "deny")

    def test_canary_and_check(self):
        code, out, err = run_script("skeptic-guard.py", ["check"], cwd=self.root, env=self.env)
        self.assertEqual(code, 2)                      # never armed
        packet = json.loads(self.arm()[1])["packet"]
        code, out, err = run_script("skeptic-guard.py", ["check"], cwd=self.root, env=self.env)
        self.assertEqual(code, 2)                      # armed, but the guard never acted
        canary = packet.replace("-input.md", "-canary.txt")
        self.assertEqual(self.hook("read", {"path": canary}), "deny")
        self.assertEqual(self.hook("read", {"path": packet}), "allow")
        code, out, err = run_script("skeptic-guard.py", ["check"], cwd=self.root, env=self.env)
        self.assertEqual((code, json.loads(out)["canary"]), (0, "denied"))
        log = next(self.state.glob("*-log.jsonl"))          # a let-through canary makes check fail
        with open(log, "a") as handle:
            import time
            handle.write(json.dumps({"ts": time.time() + 1, "tool": "read", "decision": "allow", "path": canary}) + "\n")
        code, out, err = run_script("skeptic-guard.py", ["check"], cwd=self.root, env=self.env)
        self.assertEqual(code, 2)

    def test_allow_opens_code_only(self):
        WEB = "app/web/src/"
        self.arm("--allow", WEB + "components/orders/other", "--allow", "qa-work/feature-notes/orders")
        self.assertEqual(self.hook("read", {"path": WEB + "components/orders/other/Confirm.tsx"}), "allow")
        self.assertEqual(self.hook("read", {"path": WEB + "components/orders/report/Modal.tsx"}), "deny")
        self.assertEqual(self.hook("read", {"path": "qa-work/feature-notes/orders/x.md"}), "deny")

    def test_deny_extra_and_rules_draft(self):
        write(self.root / "draft-rules.md", NOTE.replace("R-X-01", "R-D-01"))
        code, out, err = self.arm("--rules", "draft-rules.md", "--deny", "server/migrations/1_init/up.sql")
        self.assertEqual(code, 0, err)
        self.assertIn("R-D-01", Path(json.loads(out)["packet"]).read_text())
        self.assertEqual(self.hook("read", {"path": "draft-rules.md"}), "deny")
        self.assertEqual(self.hook("read", {"path": "server/migrations/1_init/up.sql"}), "deny")

    def test_empty_zones_arm_open_and_exit_2(self):
        """Nothing of the code closed (no zones, no --deny) is not 'armed': exit 2, status armed-open."""
        make_project(self.root, "")                                   # config without guards.skeptic_zones_*
        code, out, err = self.arm()
        self.assertEqual(code, 2, err)
        info = json.loads(out)
        self.assertEqual(info["status"], "armed-open")
        self.assertEqual(info["denied_paths"], [])
        self.assertIn("armed-open", " ".join(info["violations"]))
        self.assertIn("skeptic_zones", err)
        # the note, the draft and the journals stay closed even then
        self.assertEqual(self.hook("read", {"path": "qa-work/feature-notes/orders/x.md"}), "deny")

    def test_empty_zones_with_deny_is_armed_and_echoes_the_paths(self):
        make_project(self.root, "")
        code, out, err = self.arm("--deny", "server/src/handler.ts", "--deny", "server/migrations/")
        self.assertEqual(code, 0, err)
        info = json.loads(out)
        self.assertEqual(info["status"], "armed")
        self.assertEqual(info["denied_paths"], ["server/migrations", "server/src/handler.ts"])
        self.assertIn("skeptic_zones", err)                           # still warned: zones are empty
        self.assertEqual(self.hook("read", {"path": "server/src/handler.ts"}), "deny")

    def test_arm_echoes_closed_paths(self):
        code, out, err = self.arm("--deny", "server/src/routes/a.ts")
        self.assertEqual(code, 0, err)
        info = json.loads(out)
        self.assertEqual(info["status"], "armed")
        self.assertIn("server/src/routes/a.ts", info["denied_paths"])
        self.assertIn("app/web/src/components/orders/report/Modal.tsx", info["denied_paths"])
        self.assertEqual(info["zones_closed"], [])                    # files are closed, not whole zones
        # a note without citations closes the zones entirely and says which
        write(self.root / "qa-work/feature-notes/orders/bare.md", "## 3. Rules\n#### R-B-01 x\n- statement: y\n")
        code, out, _ = run_script("skeptic-guard.py", ["arm", "qa-work/feature-notes/orders/bare.md"], cwd=self.root,
                               env=self.env)
        self.assertEqual(code, 0)
        self.assertIn("server/src", json.loads(out)["zones_closed"])

    def test_ambiguous_names_close_the_feature_not_its_neighbours(self):
        """`Table/index.tsx` / `columns.tsx` exist in every feature: the note's own feature must be closed, the
        neighbours must stay open (the old base-name match did the opposite)."""
        make_project(self.root, '[guards]\nskeptic_zones_web = ["src/features"]\n')
        feats = ("laborRates", "categories", "locations")
        for feature in feats:
            for rel in ("Table/index.tsx", "Table/columns.tsx", "Header/index.tsx", "Modal.tsx"):
                write(self.root / f"src/features/{feature}/{rel}", "x\n")
        write(self.root / "qa-work/feature-notes/orders/lr.md",
                     "## 2. Code map\n- Modal: `src/features/laborRates/Modal.tsx:10`\n"
                     "- Table: `Table/index.tsx:5`, `columns.tsx:3`, `Header/index.tsx:1`\n\n"
                     "## 3. Rules\n#### R-L-01 Rate\n- statement: x\n")
        code, out, err = run_script("skeptic-guard.py", ["arm", "qa-work/feature-notes/orders/lr.md"], cwd=self.root,
                                 env=self.env)
        self.assertEqual(code, 0, err)
        info = json.loads(out)
        want = ["src/features/laborRates/Header/index.tsx", "src/features/laborRates/Modal.tsx",
                "src/features/laborRates/Table/columns.tsx", "src/features/laborRates/Table/index.tsx"]
        self.assertEqual(info["feature_files_closed"], want)
        self.assertEqual(self.hook("read", {"path": "src/features/laborRates/Table/index.tsx"}), "deny")
        self.assertEqual(self.hook("read", {"path": "src/features/laborRates/Header/index.tsx"}), "deny")
        for feature in feats[1:]:
            for rel in ("Table/index.tsx", "Header/index.tsx", "Table/columns.tsx"):
                self.assertEqual(self.hook("read", {"path": f"src/features/{feature}/{rel}"}), "allow", f"{feature}/{rel}")

    def test_unresolvable_name_is_reported_not_guessed(self):
        make_project(self.root, '[guards]\nskeptic_zones_web = ["src/features"]\n')
        for feature in ("a", "b"):
            write(self.root / f"src/features/{feature}/columns.tsx", "x\n")
        write(self.root / "src/features/a/Modal.tsx", "x\n")
        write(self.root / "qa-work/feature-notes/orders/n.md",
              "- `columns.tsx:3`\n\n#### R-N-01 x\n- statement: y\n")
        code, out, err = run_script("skeptic-guard.py", ["arm", "qa-work/feature-notes/orders/n.md"], cwd=self.root,
                                 env=self.env)
        info = json.loads(out)
        self.assertEqual(info["feature_files_closed"], [])           # no anchor: nothing is guessed from the name
        self.assertEqual(info["unresolved_citations"], ["columns.tsx"])
        self.assertIn("ambiguous citations skipped", err)

    def test_draft_instead_of_note_is_usage_error(self):
        write(self.root / "draft.md", NOTE)
        code, _, err = run_script("skeptic-guard.py", ["arm", "draft.md"], cwd=self.root, env=self.env)
        self.assertEqual(code, 64)
        self.assertIn("not a feature note", err)

    def test_note_without_citations_closes_zones(self):
        write(self.root / "qa-work/feature-notes/orders/bare.md",
                     "## 3. Rules\n#### R-B-01 x\n- statement: y\n")
        code, out, err = run_script("skeptic-guard.py", ["arm", "qa-work/feature-notes/orders/bare.md"], cwd=self.root,
                                 env=self.env)
        self.assertEqual(code, 0)
        self.assertTrue(json.loads(out)["zone_wide"])
        self.assertEqual(self.hook("read", {"path": "server/src/routes/a.ts"}), "deny")
        self.assertEqual(self.hook("read", {"path": "app/web/src/legacy/old/index.js"}), "allow")
        self.assertEqual(self.hook("read", {"path": "server/migrations/1_init/up.sql"}), "allow")
        code, out, err = run_script("skeptic-guard.py", ["arm", "qa-work/feature-notes/orders/bare.md", "--allow",
                                                      "server/src/routes"], cwd=self.root, env=self.env)
        self.assertEqual(self.hook("read", {"path": "server/src/routes/a.ts"}), "allow")
        self.assertEqual(self.hook("read", {"path": "server/src/helpers/orderReport.js"}), "deny")

    def test_missing_inputs(self):
        code, _, err = run_script("skeptic-guard.py", ["arm", "qa-work/feature-notes/orders/none.md"], cwd=self.root,
                               env=self.env)
        self.assertEqual(code, 4)
        with tempfile.TemporaryDirectory() as tmp_dir:
            code, _, err = run_script("skeptic-guard.py", ["check"], cwd=tmp_dir, env=self.env)
            self.assertEqual(code, 3)
        self.assertEqual(run_script("skeptic-guard.py", ["hook"], stdin="", cwd=self.root, env=self.env)[0], 4)
        code, out, _ = run_script("skeptic-guard.py", ["--help"])
        self.assertEqual(code, 0)
        self.assertIn("exit codes", out)
        self.assertEqual(run_script("skeptic-guard.py", ["bogus"])[0], 64)


if __name__ == "__main__":
    unittest.main()

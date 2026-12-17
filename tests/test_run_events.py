"""run-events.py: harness-written run facts (hook / show / attach)."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(__file__))
from helpers import TempProject, make_project, run_script, write  # noqa: E402

SCRIPT = "run-events.py"
SID = "11111111-aaaa-bbbb-cccc-000000000001"
RUNS = "qa-work/quality-runner/runs"


class Base(unittest.TestCase):
    EXTRA = ""

    def setUp(self):
        self.proj = TempProject(self.EXTRA)
        self.temp_project = self.proj.__enter__()
        self.addCleanup(self.proj.__exit__)
        self.root = self.temp_project.root
        (self.root / RUNS).mkdir(parents=True)
        self.buf = tempfile.mkdtemp()
        self.journal = self.root / RUNS / "2026-11-01-demo-web.md"
        self.events = self.journal.with_suffix(".events.jsonl")
        self.cwd = self.root

    def send(self, kind, sid=SID, cwd=None, **kwargs):
        event = {"kind": kind, "session_id": sid, "cwd": str(cwd or self.cwd), **kwargs}
        return run_script(SCRIPT, ["hook"], stdin=event, cwd=cwd or self.cwd, env={"QA_RUN_EVENTS_DIR": self.buf})

    def tool_after(self, kind, name, inp, **kwargs):
        return self.send("tool.after", tool={"name": name, "kind": kind, "input": inp}, **kwargs)

    def write_journal(self, text="# run\n", **kwargs):
        return self.tool_after("write", "Write", {"path": str(self.journal), "content": text}, **kwargs)

    def rows(self, path=None):
        return [json.loads(line) for line in Path(path or self.events).read_text().splitlines()]


class Hook(Base):
    def test_help(self):
        code, out, _ = run_script(SCRIPT, ["--help"])
        self.assertEqual(code, 0)
        self.assertIn("exit codes", out)
        self.assertEqual(run_script(SCRIPT, ["hook", "--help"])[0], 0)

    def test_session_without_a_journal_leaves_nothing_in_git(self):
        self.assertEqual(self.send("session.start", data={"source": "startup", "host": "m1"})[0], 0)
        self.assertFalse(self.events.exists())
        self.assertTrue((Path(self.buf) / f"{SID}.jsonl").is_file())

    def test_journal_write_binds_and_flushes_whole_buffer(self):
        self.send("session.start", data={"source": "startup", "host": "m1", "branch": "main"})
        self.send("prompt", text="please verify the feature")
        text = f"# run\n<!-- P5-PLAN session={SID} cards=3 -->\n<!-- P5-CARD session={SID} n=1 -->\n"
        self.assertEqual(self.write_journal(text)[0], 0)
        evs = [row["ev"] for row in self.rows()]
        self.assertEqual(evs[:3], ["session", "prompt", "journal"])
        marks = [row for row in self.rows() if row["ev"] == "marker"]
        self.assertEqual([(marker["phase"], marker["kind"], marker.get("n")) for marker in marks], [("P5", "CARD", 1), ("P5", "PLAN", 3)])
        self.send("turn.end", text="Card 1 done. Continue?", data={"ctx": 1234})     # later events follow
        last = self.rows()[-1]
        self.assertEqual((last["ev"], last["ctx"], last["q"]), ("turn", 1234, True))

    def test_text_gate_without_question_mark_is_recorded(self):
        self.write_journal("# run\n")
        report = "## P3 · Test cases — order rename\n`48 cases · 129 map rows`\n\n**Conclusion:** the set covers the rules.\n\n| What we found | Why it matters |\n|---|---|\n| a | b |\n\n**Decision:** OK on the set and the sample TC-1.1. *I recommend OK.*\n\nDetails: tc-file · journal\n\n**Your answer:** OK on the set and the sample TC-1.1 (recommended), or tell me what to change."
        self.send("turn.end", text=report)
        last = self.rows()[-1]
        self.assertEqual((last["ev"], last["q"], last["gate_form"]), ("turn", True, True))
        self.assertIn("OK on the set", last["ask"])
        # negative control: an ordinary turn without a gate report and without "?" is not a question
        self.send("turn.end", text="P3 closed and committed (126b184). Next Phase 4: run it in a fresh session.")
        last = self.rows()[-1]
        self.assertIsNone(last.get("q"))
        self.assertIsNone(last.get("gate_form"))
        # a "Decision:" word inside prose without the report frame is not a gate either
        self.send("turn.end", text="Decision: I will rerun TC-3.4 with the right precondition.")
        self.assertIsNone(self.rows()[-1].get("gate_form"))

    def test_show_lists_text_gate_and_keeps_it_over_a_continuation(self):
        self.write_journal("# run\n")
        self.send("turn.end", text="## P3 · Test cases — order rename\n`48 cases · 129 map rows`\n\n**Conclusion:** the set covers the rules.\n\n| What we found | Why it matters |\n|---|---|\n| a | b |\n\n**Decision:** OK on the set and the sample TC-1.1. *I recommend OK.*\n\nDetails: tc-file · journal\n\n**Your answer:** OK on the set and the sample TC-1.1 (recommended), or tell me what to change.")
        self.send("turn.end", text="Addendum: the attempt is recorded.", continuation=True)
        self.send("prompt", text="OK, go on")
        code, out, _ = run_script(SCRIPT, ["show", str(self.journal), "--json"], cwd=self.root)
        self.assertEqual(code, 0)
        gates = json.loads(out)["gates"]
        self.assertEqual(len(gates), 1)
        self.assertEqual(gates[0]["via"], "text")
        self.assertIn("OK on the set", gates[0]["ask"])
        self.assertEqual(gates[0]["answer"], "OK, go on")

    def test_shell_redirect_into_journal_binds(self):
        cmd = f"echo '<!-- P5-CARD session={SID} n=2 -->' >> {self.journal}"
        self.tool_after("shell", "Bash", {"command": cmd})
        self.assertTrue(self.events.is_file())
        reading = f"cat {self.root}/{RUNS}/2026-11-02-other-web.md"
        self.tool_after("shell", "Bash", {"command": reading}, sid="22222222-0000-0000-0000-000000000002")
        self.assertFalse((self.root / RUNS / "2026-11-02-other-web.events.jsonl").exists())

    def test_prompt_classes_and_gate_click(self):
        self.write_journal()
        self.tool_after("gate", "wrap_up", {"ask": "Approve the plan?", "options": [
            {"label": "Approve", "message": "Yes, approve the plan"}, {"label": "Change"}]})
        self.send("prompt", text="Yes, approve the plan")
        self.send("prompt", text="my own words here")
        self.send("prompt", text="/quality-runner checkout", )
        self.send("prompt", text="Task (from the session that started this one): do things")
        kinds = [(row["kind"], row.get("label")) for row in self.rows() if row["ev"] == "prompt"]
        self.assertEqual(kinds, [("click", "Approve"), ("human", None), ("command", None), ("session-msg", None)])
        gate = next(row for row in self.rows() if row["ev"] == "gate")
        self.assertEqual(gate["options"], ["Approve", "Change"])

    def test_secrets_are_redacted(self):
        self.write_journal()
        self.send("prompt", text="use password=hunter2 and Bearer abcdef123456 please")
        txt = next(row for row in self.rows() if row["ev"] == "prompt")["text"]
        self.assertNotIn("hunter2", txt)
        self.assertNotIn("abcdef123456", txt)

    def test_agents_and_channels_from_config(self):
        pass  # see HookChannels


class HookChannels(Base):
    EXTRA = '\n[guards.channel_tool_prefixes]\nweb = "mcp__browser__"\n'

    def test_channel_counts_split_main_and_sub_agent(self):
        self.write_journal()
        self.tool_after("mcp", "mcp__browser__click", {})
        self.tool_after("shell", "Bash", {"command": "curl -s https://x"})
        self.tool_after("mcp", "mcp__browser__click", {}, actor="live-verifier", actor_id="ag1")
        self.send("actor.start", actor="live-verifier", actor_id="ag1")
        self.send("tool.failed", actor="live-verifier", actor_id="ag1",
                  tool={"name": "mcp__browser__nav", "kind": "mcp", "input": {}, "error": "boom"})
        self.send("actor.end", actor="live-verifier", actor_id="ag1", data={"tokens": 900, "calls": 2, "ms": 5000})
        self.send("turn.end", text="ok")
        rows = self.rows()
        turn = next(row for row in rows if row["ev"] == "turn")
        self.assertEqual(turn["tools"], {"web": 1, "rest": 1})
        end = next(row for row in rows if row["ev"] == "agent-end")
        self.assertEqual((end["type"], end["tools"], end["usage_sum"]), ("live-verifier", {"web": 2}, 900))
        code, out, _ = run_script(SCRIPT, ["show", str(self.journal), "--json"], cwd=self.root,
                                  env={"QA_RUN_EVENTS_DIR": self.buf})
        self.assertEqual(code, 0)
        summary = json.loads(out)
        self.assertEqual(summary["channels"]["subagents"], {"web": 2})
        self.assertEqual(summary["agents"][0]["type"], "live-verifier")

    def test_inline_http_senders_count_as_rest(self):
        self.write_journal()
        sender = ("python3 - <<'PY'\nimport http.client, threading\nc = http.client.HTTPConnection('127.0.0.1', 8765)\n"
                  "c.request('PATCH', '/api/orders/2')\nPY")
        self.tool_after("shell", "Bash", {"command": sender})
        self.tool_after("shell", "Bash", {"command": "python3 -c \"import urllib.request as u; u.urlopen('http://x')\""})
        # negative control: an ordinary python3 script and a git command are not API calls
        self.tool_after("shell", "Bash", {"command": "python3 scripts/cases/check-tc-tags.py qa/tc.md"})
        self.tool_after("shell", "Bash", {"command": "git log --oneline"})
        self.send("turn.end", text="ok")
        turn = next(row for row in self.rows() if row["ev"] == "turn")
        self.assertEqual(turn["tools"], {"rest": 2})

    def test_spawn_records_an_agent_event(self):
        self.write_journal()
        self.send("tool.after", tool={"name": "Agent", "kind": "spawn", "input": {
            "role": "live-verifier", "prompt": "do it", "description": "card 1"},
            "output": {"agent_id": "ag9", "model": "small", "tokens": 10}})
        agent = next(row for row in self.rows() if row["ev"] == "agent")
        self.assertEqual((agent["id"], agent["type"], agent["model"], agent["desc"]), ("ag9", "live-verifier", "small", "card 1"))


class Protection(Base):
    def before(self, kind, name, inp):
        return self.send("tool.before", tool={"name": name, "kind": kind, "input": inp})

    def test_writes_to_the_event_file_are_blocked(self):
        self.assertEqual(self.before("write", "Write", {"path": str(self.events), "content": "x"})[0], 2)
        self.assertEqual(self.before("edit", "Edit", {"path": str(self.events), "content": "x"})[0], 2)
        code, out, err = self.before("shell", "Bash", {"command": f"echo x >> {self.events}"})
        self.assertEqual(code, 2)
        self.assertIn("harness", err)
        self.assertEqual(json.loads(out)["status"], "violation")
        self.assertEqual(self.before("shell", "Bash", {"command": f"rm {self.events}"})[0], 2)

    def test_reads_and_unrelated_writes_pass(self):
        self.assertEqual(self.before("read", "Read", {"path": str(self.events)})[0], 0)
        self.assertEqual(self.before("shell", "Bash", {"command": f"cat {self.events}"})[0], 0)
        self.assertEqual(self.before("write", "Write", {"path": str(self.journal), "content": "x"})[0], 0)
        cmd = f"git commit -m 'rm dupes' -- {self.events}"
        self.assertEqual(self.before("shell", "Bash", {"command": cmd})[0], 0)


class Commits(Base):
    # run-events finds the commits of a shell call by a wall-clock window: [now - duration_ms - 2 s, now + 1 s], where
    # "now" is when the hook runs. A test that commits and then starts the hook as a new process must not depend on how
    # fast the machine starts that process, so it reports a call duration far larger than any scheduling delay
    # (a busy machine once made the 2 s margin of `duration_ms: 500` too small - a flaky StopIteration).
    LONG_CALL_MS = 120_000

    def git(self, *args, env=None):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=self.root, check=True,
                       capture_output=True, env={**os.environ, **(env or {})})

    def test_commit_event_carries_phase_and_show_reads_it(self):
        self.git("init", "-q")
        self.write_journal()
        write(self.root / "a.txt", "a")
        self.git("add", ".")
        self.git("commit", "-q", "-m", "P5: card 1 report")
        self.tool_after("shell", "Bash", {"command": "git commit -m 'P5: card 1 report'"},
                        data={"duration_ms": self.LONG_CALL_MS})
        commit = next(row for row in self.rows() if row["ev"] == "commit")
        self.assertEqual(commit["subject"], "P5: card 1 report")
        code, out, _ = run_script(SCRIPT, ["show", str(self.events), "--json"], cwd=self.root,
                                  env={"QA_RUN_EVENTS_DIR": self.buf})
        self.assertEqual(json.loads(out)["phases"][0]["phase"], "P5")
        code, out, _ = run_script(SCRIPT, ["show", str(self.journal)], cwd=self.root, env={"QA_RUN_EVENTS_DIR": self.buf})
        self.assertEqual(code, 0)
        self.assertIn("P5", out)

    def test_commit_older_than_the_call_window_is_not_attributed_to_the_call(self):
        """The window still means something: a commit made long before the call is not this call's commit."""
        self.git("init", "-q")
        self.write_journal()
        write(self.root / "a.txt", "a")
        self.git("add", ".")
        old = "2020-01-01T00:00:00+0000"
        self.git("commit", "-q", "-m", "P5: ancient", env={"GIT_AUTHOR_DATE": old, "GIT_COMMITTER_DATE": old})
        self.tool_after("shell", "Bash", {"command": "git commit -m 'P5: ancient'"}, data={"duration_ms": 500})
        self.assertFalse([row for row in self.rows() if row["ev"] == "commit"])


class ShowAndAttach(Base):
    def test_show_without_an_event_file_is_an_error(self):
        code, _, err = run_script(SCRIPT, ["show", str(self.journal)], cwd=self.root, env={"QA_RUN_EVENTS_DIR": self.buf})
        self.assertEqual(code, 4)
        self.assertIn("no event file", err)

    def test_attach_binds_a_session_that_never_wrote_a_journal(self):
        self.send("session.start", data={"source": "startup"})
        self.send("prompt", text="hello there")
        self.assertFalse(self.events.exists())
        write(self.journal, "# run\n")
        code, out, _ = run_script(SCRIPT, ["attach", SID[:8], str(self.journal)], cwd=self.root,
                                  env={"QA_RUN_EVENTS_DIR": self.buf})
        self.assertEqual(code, 0, out)
        self.assertEqual(json.loads(out)["action"], "attached")
        self.assertEqual([row["ev"] for row in self.rows()], ["session", "prompt", "journal"])

    def test_attach_errors(self):
        env = {"QA_RUN_EVENTS_DIR": self.buf}
        self.assertEqual(run_script(SCRIPT, ["attach", "nosuch", str(self.journal)], cwd=self.root, env=env)[0], 4)
        self.send("session.start")
        self.assertEqual(run_script(SCRIPT, ["attach", SID, str(self.root / "README.md")], cwd=self.root, env=env)[0], 64)
        self.assertEqual(run_script(SCRIPT, ["attach"], cwd=self.root, env=env)[0], 64)


class Worktrees(unittest.TestCase):
    def test_tail_of_a_session_is_pulled_into_the_next_worktree(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_dir = os.path.realpath(tmp_dir)
            for worktree in "ab":
                (Path(tmp_dir) / "repo/.claude/worktrees" / worktree / RUNS).mkdir(parents=True)
            tree_a = make_project(Path(tmp_dir) / "repo/.claude/worktrees/a")
            tree_b = make_project(Path(tmp_dir) / "repo/.claude/worktrees/b")
            buf = os.path.join(tmp_dir, "buf")
            name = "2026-11-01-demo-web.md"
            journal_a, journal_b = tree_a / RUNS / name, tree_b / RUNS / name
            sid_a, sid_b = "aaaaaaaa-0000-0000-0000-000000000001", "bbbbbbbb-0000-0000-0000-000000000002"

            def send(proj, sid, kind, **kwargs):
                event = {"kind": kind, "session_id": sid, "cwd": str(proj), **kwargs}
                return run_script(SCRIPT, ["hook"], stdin=event, cwd=proj, env={"QA_RUN_EVENTS_DIR": buf})

            send(tree_a, sid_a, "tool.after", tool={"name": "Write", "kind": "write", "input": {"path": str(journal_a), "content": "x"}})
            send(tree_a, sid_a, "prompt", text="a human tail written after the gate commit")
            send(tree_b, sid_b, "tool.after", tool={"name": "Write", "kind": "write", "input": {"path": str(journal_b), "content": "x"}})
            texts = [json.loads(line).get("text") for line in journal_b.with_suffix(".events.jsonl").read_text().splitlines()]
            self.assertIn("a human tail written after the gate commit", texts)


class Errors(unittest.TestCase):
    def test_missing_config_is_exit_3(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            event = {"kind": "prompt", "session_id": SID, "cwd": os.path.realpath(tmp_dir), "text": "x"}
            self.assertEqual(run_script(SCRIPT, ["hook"], stdin=event, cwd=tmp_dir)[0], 3)

    def test_bad_event_is_exit_4_and_no_subcommand_is_64(self):
        with TempProject() as project:
            self.assertEqual(run_script(SCRIPT, ["hook"], stdin="", cwd=project.root)[0], 4)
            self.assertEqual(run_script(SCRIPT, ["hook"], stdin="{bad", cwd=project.root)[0], 4)
            self.assertEqual(run_script(SCRIPT, ["hook"], stdin={"kind": "bogus"}, cwd=project.root)[0], 4)
            self.assertEqual(run_script(SCRIPT, [], cwd=project.root)[0], 64)
            self.assertEqual(run_script(SCRIPT, ["extract", "x"], cwd=project.root)[0], 64)   # dropped; lives in the adapter

    def test_event_without_session_id_is_not_recorded_but_not_an_error(self):
        with TempProject() as project:
            code, out, _ = run_script(SCRIPT, ["hook"], stdin={"kind": "prompt", "cwd": str(project.root), "text": "x"},
                                      cwd=project.root, env={"QA_RUN_EVENTS_DIR": tempfile.mkdtemp()})
            self.assertEqual(code, 0)
            self.assertFalse(json.loads(out)["recorded"])


if __name__ == "__main__":
    unittest.main()

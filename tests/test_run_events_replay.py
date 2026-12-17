"""Reader side of the transcript replay: replayed rows replace the hook's rows up to the replay moment."""
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

from helpers import make_project, run_script, script, write

SID = "aaaa1111-0000-0000-0000-000000000001"
REPLAYED_AT = "2026-11-07T00:00:00Z"


def load_module():
    spec = importlib.util.spec_from_file_location("run_events_under_test", script("run-events.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def row(event, ts, **kwargs):
    return {"ts": ts, "sid": SID, "ev": event, **kwargs}


def replay_row(event, ts, **kwargs):
    return row(event, ts, src="transcript", **kwargs)


class ReadEventsReplay(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "run.events.jsonl"
        hook = [row("session", "2026-10-26T10:00:00Z", host="h", cwd="/w", tools={"rest": 1}),
                row("prompt", "2026-10-26T10:01:00Z", kind="human", text="hook copy"),
                row("commit", "2026-10-26T10:02:00Z", sha="abc1234", subject="P5: kept only by the hook", branch="b1"),
                row("commit", "2026-10-26T10:02:30Z", sha="def5678", subject="P5: in both", branch="feature/x"),
                row("turn", "2026-10-26T10:03:00Z", tail="hook turn"),
                row("end", "2026-10-26T10:04:00Z", reason="other", tools={"rest": 2}),
                row("prompt", "2026-11-08T09:00:00Z", kind="human", text="written after the replay")]
        replay = [replay_row("session", "2026-10-26T10:00:00Z", host="h", replayed_at=REPLAYED_AT),
                  replay_row("prompt", "2026-10-26T10:01:00Z", kind="human", text="replay copy"),
                  replay_row("commit", "2026-10-26T10:02:30Z", sha="def5678", subject="P5: in both"),
                  replay_row("turn", "2026-10-26T10:03:00Z", tail="replay turn")]
        self.path.write_text("".join(json.dumps(row) + "\n" for row in hook + replay), encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def test_replay_replaces_hook_rows_up_to_the_replay_moment(self):
        out = load_module().read_events(str(self.path))
        texts = [event.get("text") or event.get("tail") for event in out if event["ev"] in ("prompt", "turn")]
        self.assertNotIn("hook copy", texts)
        self.assertNotIn("hook turn", texts)
        self.assertIn("replay copy", texts)
        self.assertIn("replay turn", texts)
        self.assertIn("written after the replay", texts)              # the hook's later rows stay
        shas = {event["sha"] for event in out if event["ev"] == "commit"}
        self.assertEqual(shas, {"abc1234", "def5678"})                  # a commit only the hook saw stays
        self.assertEqual(sum(1 for event in out if event["ev"] == "commit" and event["sha"] == "def5678"), 1)
        both = next(event for event in out if event.get("sha") == "def5678")
        self.assertEqual(both["branch"], "feature/x")                   # the replay has no branch: taken from the hook
        sessions = [event for event in out if event["ev"] == "session"]
        self.assertEqual(len(sessions), 2)                              # session/end of the hook stay, without counters
        self.assertTrue(all("tools" not in event for event in out if event["ev"] in ("session", "end") and event.get("src") != "transcript"))

    def test_replay_without_replayed_at_replaces_nothing(self):
        rows = [json.loads(line) for line in self.path.read_text().splitlines()]
        for row in rows:
            row.pop("replayed_at", None)
        self.path.write_text("".join(json.dumps(row) + "\n" for row in rows))
        out = load_module().read_events(str(self.path))
        texts = [event.get("text") for event in out if event["ev"] == "prompt"]
        self.assertIn("hook copy", texts)
        self.assertIn("replay copy", texts)

    def test_show_json_reports_replayed_sessions(self):
        root = make_project(self.tmp.name)
        runs = root / "qa-work/quality-runner/runs"
        target = write(runs / "run.events.jsonl", self.path.read_text())
        code, out, err = run_script("run-events.py", ["show", str(target), "--json"], cwd=root)
        self.assertEqual(code, 0, err)
        result = json.loads(out)
        self.assertEqual(result["replayed"], [SID])
        self.assertEqual(result["prompts"]["human"], 2)                      # replay copy + the one written after


if __name__ == "__main__":
    unittest.main()

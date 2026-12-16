"""Claude Code adapter: tokens per model from transcripts (main session scan, sub-agents, replay)."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from helpers import REPO  # noqa: E402

sys.path.insert(0, str(REPO / "adapters" / "claude-code"))
import _claude as C  # noqa: E402
import normalize  # noqa: E402


def rec(req, model, i, o, cw=0, cr=0, side=False, ts="2026-12-11T10:00:00Z"):
    return {"type": "assistant", "requestId": req, "isSidechain": side, "timestamp": ts,
            "message": {"model": model, "usage": {"input_tokens": i, "output_tokens": o,
                                                  "cache_creation_input_tokens": cw, "cache_read_input_tokens": cr},
                        "content": [{"type": "text", "text": "x"}]}}


class Scan(unittest.TestCase):
    def test_usage_per_model_last_record_of_a_request_counts(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "t.jsonl"
            lines = [rec("r1", "claude-opus-5-5", 10, 5, 100, 1000), rec("r1", "claude-opus-5-5", 10, 50, 100, 1000),
                     rec("r2", "claude-sonnet-5-5", 3, 7), rec("r3", "<synthetic>", 0, 0),
                     rec("r4", "claude-opus-5-5", 1, 1, side=True)]
            p.write_text("".join(json.dumps(x) + "\n" for x in lines))
            st = {}
            peak, comps, usage, _ = C.scan(str(p), st)
            self.assertEqual(usage, {"claude-opus-5-5": {"in": 10, "out": 50, "cw": 100, "cr": 1000},
                                     "claude-sonnet-5-5": {"in": 3, "out": 7, "cw": 0, "cr": 0}})
            self.assertEqual(peak, 1110)
            with open(p, "a") as f:
                f.write(json.dumps(rec("r5", "claude-opus-5-5", 2, 2)) + "\n")
            self.assertEqual(C.scan(str(p), st)[2], {"claude-opus-5-5": {"in": 2, "out": 2, "cw": 0, "cr": 0}})

    def test_agent_usage_keeps_the_split(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "agent-x.jsonl"
            p.write_text(json.dumps(rec("r1", "claude-sonnet-5-5", 1, 2, 3, 4)) + "\n")
            u = C.agent_usage(str(p))
            self.assertEqual(u["tokens"], 10)
            self.assertEqual(u["usage"], {"claude-sonnet-5-5": {"in": 1, "out": 2, "cw": 3, "cr": 4}})

    def test_turn_and_session_end_events_carry_usage(self):
        usage = {"m": {"in": 1, "out": 2, "cw": 0, "cr": 0}}
        ev = normalize.to_event({"hook_event_name": "Stop", "session_id": "s", "_ctx": 5, "_usage": usage})
        self.assertEqual(ev["data"], {"ctx": 5, "usage": usage})
        ev = normalize.to_event({"hook_event_name": "SessionEnd", "session_id": "s", "reason": "exit", "_usage": usage})
        self.assertEqual(ev["data"]["usage"], usage)


if __name__ == "__main__":
    unittest.main()

#!/usr/bin/env python3
"""Output hygiene hooks: keep large tool output out of the context.

WHY. Everything a tool returns lands in the context and is re-read by every following request. Measured on live
runs: tracker MCP output in the hundreds of thousands of characters, test-case files and feature notes read whole and
rewritten whole, hundreds of screenshots read through the file reader. "Do not read it whole" in prose does not hold,
so this hook does. The part-wise readers are `scripts/cases/tc.py` and `scripts/cases/note-section.py`.

This is a Claude Code adapter script: it reads the native hook payload on stdin.

WHAT IT DOES
  pre  (PreToolUse):
    1. `Read` of a test-case file (`qa.test_cases` dir) or a feature note (`qa.feature_notes` dir) over
       `guards.big_file_chars` (default 40000) without `limit` (or with `limit` > 600), and a shell `cat` of such a
       file (the threshold is in bytes) - denied, with the address of the part-wise reader.
    2. `Write` over such a file that keeps >= 80% of its lines - denied: that is a spot edit (Edit, `tc.py verdict`,
       `insert-static-verdicts.py`). A real rewrite (new content) passes.
    3. A frame into the context during the Phase 5 window (`Read` of png/jpg/webp/gif, or a tool matching
       `guards.frame_tools`): at most `guards.frames_per_card` (default 2) per card for the main session (the counter
       resets at a P5-CARD / P5-DISPATCHER marker), at most `guards.frames_per_agent` (default 2) per sub-agent run.
       Beyond that - denied: the frame stays a file, the path goes into the report and verdict.
  post (PostToolUse): output of a tool whose name matches a regex in `guards.output_cap_tool_patterns` (default: none)
       over `guards.output_cap_chars` (default 6000) characters is written in full to `<qa.root>/.tool-output/`;
       the context gets the first characters plus the path and size (hookSpecificOutput.updatedToolOutput).

PreToolUse denials are the JSON `hookSpecificOutput.permissionDecision: "deny"` with exit 0 (the adapter convention).
A project without quality-runner.toml is not a quality-runner project: exit 0, silently.

Usage:
  output-hygiene.py pre|post [--config FILE]     (hook payload on stdin)
"""
from __future__ import annotations

import collections
import json
import os
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _claude  # noqa: E402

_claude.use_scripts_on_path()
import _pyguard  # noqa: E402

_pyguard.defer()   # a hook: outside a quality-runner project it stays silent on any Python; checked in main()
import _common  # noqa: E402
import _config  # noqa: E402
import _journal  # noqa: E402
import normalize  # noqa: E402

GATE = "output-hygiene"
MAX_LIMIT = 600
KEEP = 0.8
IMAGE = re.compile(r"\.(?:png|jpe?g|webp|gif)$", re.I)


def opt(cfg: _config.Config, key: str, default):
    value = cfg.get(key)
    return default if value in (None, "", "none") else value


def opt_list(cfg: _config.Config, key: str) -> list[str]:
    value = cfg.get(key)
    if value in (None, "", "none"):
        return []
    return [value] if isinstance(value, str) else [str(item) for item in value]


class Hygiene:
    def __init__(self, cfg: _config.Config):
        self.cfg = cfg
        self.big = int(opt(cfg, "guards.big_file_chars", 40000))
        self.cap = int(opt(cfg, "guards.output_cap_chars", 6000))
        self.frames_card = int(opt(cfg, "guards.frames_per_card", 2))
        self.frames_agent = int(opt(cfg, "guards.frames_per_agent", 2))
        self.tc_rel = cfg.rel(cfg.base_dir("qa.test_cases")).rstrip("/")
        self.note_rel = cfg.rel(cfg.base_dir("qa.feature_notes")).rstrip("/")
        self.large = re.compile(rf"(?:{re.escape(self.tc_rel)}|{re.escape(self.note_rel)})/[^\s\"'|;&>]+\.md")
        self.cap_tools = [re.compile(pattern) for pattern in opt_list(cfg, "guards.output_cap_tool_patterns")]
        self.frame_tools = [re.compile(pattern) for pattern in opt_list(cfg, "guards.frame_tools")]
        self.runs = cfg.path("qa.runs")
        self.scripts = _claude.scripts_dir() / "cases"           # tc.py and note-section.py

    # -- helpers -----------------------------------------------------------------------------------
    def state_dir(self) -> Path:
        folder = Path(os.environ.get("QA_HYGIENE_STATE") or (_claude.state_home() / "hygiene"))
        folder.mkdir(parents=True, exist_ok=True)
        return folder

    @staticmethod
    def size(path) -> int:
        try:
            return os.path.getsize(path)
        except OSError:
            return -1

    @staticmethod
    def resolve(path: str, cwd: str) -> str:
        if not path:
            return ""
        return path if os.path.isabs(path) else os.path.join(cwd or ".", path)

    def hint(self, path: str) -> str:
        if f"{self.tc_rel}/" in path:
            return (f"test cases - by case: `python3 {self.scripts}/tc.py toc {path}` (list with line numbers) and "
                    f"`tc.py show {path} TC-normalize.M` (one case); a verdict - `tc.py verdict`.")
        return (f"the note - by section: `python3 {self.scripts}/note-section.py {path} --phase P{{N}}` or `--toc` "
                "(line ranges for `Read` with offset/limit).")

    # -- pre -----------------------------------------------------------------------------------------
    def check_read(self, tool: str, tool_input: dict, cwd: str):
        if tool == "Read":
            path = tool_input.get("file_path") or ""
            if not self.large.search(path):
                return None
            lim = tool_input.get("limit")
            if lim and int(lim) <= MAX_LIMIT:
                return None
            size = self.size(self.resolve(path, cwd))
            if size > self.big:
                return (f"{GATE}: `Read` of the whole {path} ({size // 1000}k bytes) - the entire file would land in the "
                        f"context and be re-read by every request. Use {self.hint(path)} A line range - `Read` with "
                        f"`limit` <= {MAX_LIMIT}.")
        if tool == "Bash":
            cmd = tool_input.get("command") or ""
            for match in re.finditer(r"(?:^|[;&|(]\s*)(?:cat|less|more)((?:\s+-\w+)*)\s+[\"']?((?:[^\s;&|\"']*/)?"
                                 + self.large.pattern + ")", cmd, re.M):
                if re.match(r"[\"']?\s*(?:\||>)", cmd[match.end():]):     # pipe or redirect: not whole into the context
                    continue
                path = match.group(2)
                size = self.size(self.resolve(path, cwd))
                if size > self.big:
                    return f"{GATE}: `cat` of the whole {path} ({size // 1000}k bytes). Use {self.hint(path)}"
        return None

    def check_write(self, tool_input: dict, cwd: str):
        path = tool_input.get("file_path") or ""
        if not self.large.search(path):
            return None
        full_path = self.resolve(path, cwd)
        if self.size(full_path) <= self.big:
            return None
        try:
            old = open(full_path, encoding="utf-8").read().split("\n")
        except OSError:
            return None
        # Empty and short structural lines (`---`, `**Steps:**`, a group heading) occur in any rewrite from a template;
        # they are not counted, otherwise a real rewrite would look like a copy.
        sig = lambda lines: [line.strip() for line in lines if len(line.strip()) >= 25]   # noqa: E731
        old = sig(old)
        new = sig((tool_input.get("content") or "").split("\n"))
        kept = sum((collections.Counter(old) & collections.Counter(new)).values()) / max(len(old), 1)
        if kept < KEEP:
            return None
        return (f"{GATE}: `Write` rewrites {path} ({self.size(full_path) // 1000}k bytes) and keeps {kept:.0%} of its lines - that is "
                "a spot edit, and a full rewrite puts the whole file into the context twice. Change only what changed: "
                f"`Edit` in place; a case verdict - `python3 {self.scripts}/tc.py verdict <TC file> TC-normalize.M "
                f"--live|--static|--ios`; static verdicts in a batch - `insert-static-verdicts.py`. A real rewrite (new "
                "content) is not stopped by this guard.")

    def frame_call(self, tool: str, tool_input: dict):
        if tool == "Read" and IMAGE.search(tool_input.get("file_path") or ""):
            return tool_input.get("file_path")
        if any(pattern.fullmatch(tool) for pattern in self.frame_tools):
            return tool
        return None

    def check_frame(self, payload: dict, tool: str, tool_input: dict):
        what = self.frame_call(tool, tool_input)
        if not what:
            return None
        sid = (payload.get("session_id") or "").strip()
        win = _journal.live_window(self.runs, sid)
        if not win:
            return None
        journal = win[0]
        agent = (payload.get("agent_id") or "").strip()
        if agent or payload.get("agent_type"):
            key, cap, unit = f"agent:{agent or payload.get('agent_type')}", self.frames_agent, "per sub-agent run"
        else:
            tail = journal.read_text(encoding="utf-8")
            esc = re.escape(sid)
            plan = list(re.finditer(rf"<!--\s*{_journal.LIVE_PHASE}-{_journal.K_PLAN}\s+session={esc}\b", tail))
            tail = tail[plan[-1].end():] if plan else tail
            cards = len(re.findall(rf"<!--\s*{_journal.LIVE_PHASE}-(?:{_journal.K_CARD}|{_journal.K_DISPATCHER})\s+session={esc}\b", tail))
            key, cap, unit = f"main:{journal.name}:{len(plan)}:{cards}", self.frames_card, "per card"
        state_file = self.state_dir() / f"{sid or 'nosession'}.json"
        try:
            state = json.loads(state_file.read_text())
        except Exception:  # noqa: BLE001
            state = {}
        used = state.get(key, 0)
        if used >= cap:
            return (f"{GATE}: during Phase 5 a frame goes into the context only where the verdict rests on it; the "
                    f"limit of {cap} {unit} is used up ({what}). The frame stays a file - the path goes into the report "
                    "and the verdict. "
                    + ("Screen text and state - the accessibility snapshot (web) or the view hierarchy (mobile); a "
                       "mobile frame into a file - the device tool's screenshot command."
                       if unit != "per card" else
                       "Ask the executor in the card for what is on the screen (text from the snapshot / hierarchy), "
                       "not for the frame."))
        state[key] = used + 1
        state_file.write_text(json.dumps(state))
        return None

    def decide_pre(self, payload: dict):
        tool = payload.get("tool_name") or ""
        tool_input = payload.get("tool_input") or {}
        cwd = payload.get("cwd") or "."
        msg = None
        if tool in ("Read", "Bash"):
            msg = self.check_read(tool, tool_input, cwd)
        if not msg and tool == "Write":
            msg = self.check_write(tool_input, cwd)
        msg = msg or self.check_frame(payload, tool, tool_input)
        return (2, msg) if msg else (0, "")

    # -- post ----------------------------------------------------------------------------------------
    @staticmethod
    def text_of(resp):
        """(text, shape) of a tool response: a list of blocks, {content: [...]} or a string."""
        if isinstance(resp, str):
            return resp, "str"
        blocks = resp.get("content") if isinstance(resp, dict) else resp
        if not isinstance(blocks, list):
            return None, None
        if any(not isinstance(block, dict) or block.get("type") != "text" for block in blocks):
            return None, None
        return "\n".join(block.get("text", "") for block in blocks), ("dict" if isinstance(resp, dict) else "list")

    def decide_post(self, payload: dict):
        tool = payload.get("tool_name") or ""
        if not any(pattern.search(tool) for pattern in self.cap_tools):
            return None
        text, shape = self.text_of(payload.get("tool_response"))
        if text is None or len(text) <= self.cap:
            return None
        root = self.cfg.root
        out = self.cfg.abs(str(self.cfg.get("qa.root", "qa-work"))) / ".tool-output"
        out.mkdir(parents=True, exist_ok=True)
        # Unique: two calls in the same second must not write to one file.
        out_file = out / (f"{time.strftime('%Y%m%d-%H%M%S')}-{(payload.get('session_id') or 'x')[:8]}-{tool.split('__')[-1]}-"
                   f"{os.getpid()}-{time.time_ns() % 10**9}.txt")
        try:                                                # one-line JSON -> a line per field: Read/grep in parts
            full = json.dumps(json.loads(text), ensure_ascii=False, indent=1)
        except ValueError:
            full = text
        out_file.write_text(full, encoding="utf-8")
        rel = os.path.relpath(out_file, root)
        short = (text[:self.cap] + f"\n\n... [{GATE}: truncated - showing {self.cap} of {len(text)} characters; the "
                 f"full output is in `{rel}` (grep, or Read with offset/limit; exports and full lists - from the file "
                 "only). Narrow the query (filter, count).]")
        if shape == "str":
            new = short
        elif shape == "dict":
            new = dict(payload["tool_response"])
            new["content"] = [{"type": "text", "text": short}]
        else:
            new = [{"type": "text", "text": short}]
        return {"hookSpecificOutput": {"hookEventName": "PostToolUse", "updatedToolOutput": new}}


def main(argv: list[str]) -> int:
    cfg_arg, argv = _common.split_config_arg(argv)
    parser = _common.make_parser(GATE + ".py", __doc__, "output-hygiene.py {pre,post} [--config FILE]")
    parser.add_argument("mode", choices=["pre", "post"], help="pre: PreToolUse payload; post: PostToolUse payload")
    args = parser.parse_args(argv)
    try:
        payload = json.loads(sys.stdin.read())
        assert isinstance(payload, dict)
    except Exception:  # noqa: BLE001
        print(f"{GATE}: stdin is not a JSON hook payload", file=sys.stderr)
        return _common.EXIT_ERROR
    cwd = payload.get("cwd") or os.getcwd()
    if not cfg_arg and not normalize.has_quality_runner(cwd):
        return 0                                           # not a quality-runner project
    if not _pyguard.ok():
        return _claude.old_python_answer(payload.get("session_id"))
    cfg = _config.load_for_dir(cfg_arg, cwd)
    hygiene = Hygiene(cfg)
    if args.mode == "pre":
        code, msg = hygiene.decide_pre(payload)
        if code:
            print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                                     "permissionDecisionReason": msg}}, ensure_ascii=False))
        return 0
    res = hygiene.decide_post(payload)
    if res:
        print(json.dumps(res, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    _common.run(main)

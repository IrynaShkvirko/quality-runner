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
import _claude as C  # noqa: E402

C.use_scripts_on_path()
import _pyguard  # noqa: E402

_pyguard.defer()   # a hook: outside a quality-runner project it stays silent on any Python; checked in main()
import _common  # noqa: E402
import _config  # noqa: E402
import _journal as J  # noqa: E402
import normalize as N  # noqa: E402

GATE = "output-hygiene"
MAX_LIMIT = 600
KEEP = 0.8
IMAGE = re.compile(r"\.(?:png|jpe?g|webp|gif)$", re.I)


def opt(cfg: _config.Config, key: str, default):
    v = cfg.get(key)
    return default if v in (None, "", "none") else v


def opt_list(cfg: _config.Config, key: str) -> list[str]:
    v = cfg.get(key)
    if v in (None, "", "none"):
        return []
    return [v] if isinstance(v, str) else [str(x) for x in v]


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
        self.cap_tools = [re.compile(p) for p in opt_list(cfg, "guards.output_cap_tool_patterns")]
        self.frame_tools = [re.compile(p) for p in opt_list(cfg, "guards.frame_tools")]
        self.runs = cfg.path("qa.runs")
        self.scripts = C.scripts_dir() / "cases"           # tc.py and note-section.py

    # -- helpers -----------------------------------------------------------------------------------
    def state_dir(self) -> Path:
        d = Path(os.environ.get("QA_HYGIENE_STATE") or (C.state_home() / "hygiene"))
        d.mkdir(parents=True, exist_ok=True)
        return d

    @staticmethod
    def size(path) -> int:
        try:
            return os.path.getsize(path)
        except OSError:
            return -1

    @staticmethod
    def resolve(p: str, cwd: str) -> str:
        if not p:
            return ""
        return p if os.path.isabs(p) else os.path.join(cwd or ".", p)

    def hint(self, path: str) -> str:
        if f"{self.tc_rel}/" in path:
            return (f"test cases - by case: `python3 {self.scripts}/tc.py toc {path}` (list with line numbers) and "
                    f"`tc.py show {path} TC-N.M` (one case); a verdict - `tc.py verdict`.")
        return (f"the note - by section: `python3 {self.scripts}/note-section.py {path} --phase P{{N}}` or `--toc` "
                "(line ranges for `Read` with offset/limit).")

    # -- pre -----------------------------------------------------------------------------------------
    def check_read(self, tool: str, ti: dict, cwd: str):
        if tool == "Read":
            p = ti.get("file_path") or ""
            if not self.large.search(p):
                return None
            lim = ti.get("limit")
            if lim and int(lim) <= MAX_LIMIT:
                return None
            n = self.size(self.resolve(p, cwd))
            if n > self.big:
                return (f"{GATE}: `Read` of the whole {p} ({n // 1000}k bytes) - the entire file would land in the "
                        f"context and be re-read by every request. Use {self.hint(p)} A line range - `Read` with "
                        f"`limit` <= {MAX_LIMIT}.")
        if tool == "Bash":
            cmd = ti.get("command") or ""
            for m in re.finditer(r"(?:^|[;&|(]\s*)(?:cat|less|more)((?:\s+-\w+)*)\s+[\"']?((?:[^\s;&|\"']*/)?"
                                 + self.large.pattern + ")", cmd, re.M):
                if re.match(r"[\"']?\s*(?:\||>)", cmd[m.end():]):     # pipe or redirect: not whole into the context
                    continue
                p = m.group(2)
                n = self.size(self.resolve(p, cwd))
                if n > self.big:
                    return f"{GATE}: `cat` of the whole {p} ({n // 1000}k bytes). Use {self.hint(p)}"
        return None

    def check_write(self, ti: dict, cwd: str):
        p = ti.get("file_path") or ""
        if not self.large.search(p):
            return None
        f = self.resolve(p, cwd)
        if self.size(f) <= self.big:
            return None
        try:
            old = open(f, encoding="utf-8").read().split("\n")
        except OSError:
            return None
        # Empty and short structural lines (`---`, `**Steps:**`, a group heading) occur in any rewrite from a template;
        # they are not counted, otherwise a real rewrite would look like a copy.
        sig = lambda ls: [l.strip() for l in ls if len(l.strip()) >= 25]   # noqa: E731
        old = sig(old)
        new = sig((ti.get("content") or "").split("\n"))
        kept = sum((collections.Counter(old) & collections.Counter(new)).values()) / max(len(old), 1)
        if kept < KEEP:
            return None
        return (f"{GATE}: `Write` rewrites {p} ({self.size(f) // 1000}k bytes) and keeps {kept:.0%} of its lines - that is "
                "a spot edit, and a full rewrite puts the whole file into the context twice. Change only what changed: "
                f"`Edit` in place; a case verdict - `python3 {self.scripts}/tc.py verdict <TC file> TC-N.M "
                f"--live|--static|--ios`; static verdicts in a batch - `insert-static-verdicts.py`. A real rewrite (new "
                "content) is not stopped by this guard.")

    def frame_call(self, tool: str, ti: dict):
        if tool == "Read" and IMAGE.search(ti.get("file_path") or ""):
            return ti.get("file_path")
        if any(rx.fullmatch(tool) for rx in self.frame_tools):
            return tool
        return None

    def check_frame(self, p: dict, tool: str, ti: dict):
        what = self.frame_call(tool, ti)
        if not what:
            return None
        sid = (p.get("session_id") or "").strip()
        win = J.live_window(self.runs, sid)
        if not win:
            return None
        journal = win[0]
        agent = (p.get("agent_id") or "").strip()
        if agent or p.get("agent_type"):
            key, cap, unit = f"agent:{agent or p.get('agent_type')}", self.frames_agent, "per sub-agent run"
        else:
            tail = journal.read_text(encoding="utf-8")
            esc = re.escape(sid)
            plan = list(re.finditer(rf"<!--\s*{J.P5}-{J.K_PLAN}\s+session={esc}\b", tail))
            tail = tail[plan[-1].end():] if plan else tail
            n = len(re.findall(rf"<!--\s*{J.P5}-(?:{J.K_CARD}|{J.K_DISPATCHER})\s+session={esc}\b", tail))
            key, cap, unit = f"main:{journal.name}:{len(plan)}:{n}", self.frames_card, "per card"
        sf = self.state_dir() / f"{sid or 'nosession'}.json"
        try:
            st = json.loads(sf.read_text())
        except Exception:  # noqa: BLE001
            st = {}
        used = st.get(key, 0)
        if used >= cap:
            return (f"{GATE}: during Phase 5 a frame goes into the context only where the verdict rests on it; the "
                    f"limit of {cap} {unit} is used up ({what}). The frame stays a file - the path goes into the report "
                    "and the verdict. "
                    + ("Screen text and state - the accessibility snapshot (web) or the view hierarchy (mobile); a "
                       "mobile frame into a file - the device tool's screenshot command."
                       if unit != "per card" else
                       "Ask the executor in the card for what is on the screen (text from the snapshot / hierarchy), "
                       "not for the frame."))
        st[key] = used + 1
        sf.write_text(json.dumps(st))
        return None

    def decide_pre(self, p: dict):
        tool = p.get("tool_name") or ""
        ti = p.get("tool_input") or {}
        cwd = p.get("cwd") or "."
        msg = None
        if tool in ("Read", "Bash"):
            msg = self.check_read(tool, ti, cwd)
        if not msg and tool == "Write":
            msg = self.check_write(ti, cwd)
        msg = msg or self.check_frame(p, tool, ti)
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
        if any(not isinstance(b, dict) or b.get("type") != "text" for b in blocks):
            return None, None
        return "\n".join(b.get("text", "") for b in blocks), ("dict" if isinstance(resp, dict) else "list")

    def decide_post(self, p: dict):
        tool = p.get("tool_name") or ""
        if not any(rx.search(tool) for rx in self.cap_tools):
            return None
        text, shape = self.text_of(p.get("tool_response"))
        if text is None or len(text) <= self.cap:
            return None
        root = self.cfg.root
        out = self.cfg.abs(str(self.cfg.get("qa.root", "qa-work"))) / ".tool-output"
        out.mkdir(parents=True, exist_ok=True)
        # Unique: two calls in the same second must not write to one file.
        f = out / (f"{time.strftime('%Y%m%d-%H%M%S')}-{(p.get('session_id') or 'x')[:8]}-{tool.split('__')[-1]}-"
                   f"{os.getpid()}-{time.time_ns() % 10**9}.txt")
        try:                                                # one-line JSON -> a line per field: Read/grep in parts
            full = json.dumps(json.loads(text), ensure_ascii=False, indent=1)
        except ValueError:
            full = text
        f.write_text(full, encoding="utf-8")
        rel = os.path.relpath(f, root)
        short = (text[:self.cap] + f"\n\n... [{GATE}: truncated - showing {self.cap} of {len(text)} characters; the "
                 f"full output is in `{rel}` (grep, or Read with offset/limit; exports and full lists - from the file "
                 "only). Narrow the query (filter, count).]")
        if shape == "str":
            new = short
        elif shape == "dict":
            new = dict(p["tool_response"])
            new["content"] = [{"type": "text", "text": short}]
        else:
            new = [{"type": "text", "text": short}]
        return {"hookSpecificOutput": {"hookEventName": "PostToolUse", "updatedToolOutput": new}}


def main(argv: list[str]) -> int:
    cfg_arg, argv = _common.split_config_arg(argv)
    ap = _common.make_parser(GATE + ".py", __doc__, "output-hygiene.py {pre,post} [--config FILE]")
    ap.add_argument("mode", choices=["pre", "post"], help="pre: PreToolUse payload; post: PostToolUse payload")
    a = ap.parse_args(argv)
    try:
        p = json.loads(sys.stdin.read())
        assert isinstance(p, dict)
    except Exception:  # noqa: BLE001
        print(f"{GATE}: stdin is not a JSON hook payload", file=sys.stderr)
        return _common.EXIT_ERROR
    cwd = p.get("cwd") or os.getcwd()
    if not cfg_arg and not N.has_quality_runner(cwd):
        return 0                                           # not a quality-runner project
    if not _pyguard.ok():
        return C.old_python_answer(p.get("session_id"))
    cfg = _config.load_for_dir(cfg_arg, cwd)
    h = Hygiene(cfg)
    if a.mode == "pre":
        code, msg = h.decide_pre(p)
        if code:
            print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                                     "permissionDecisionReason": msg}}, ensure_ascii=False))
        return 0
    res = h.decide_post(p)
    if res:
        print(json.dumps(res, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    _common.run(main)

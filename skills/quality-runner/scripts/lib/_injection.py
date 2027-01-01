"""Prompt-injection and malicious-script detector: plain-text heuristics over untrusted text (ticket, PR, design
excerpts; Phase 5 observations; code under test).

It is a tripwire, not a boundary. It finds instructions written plainly, hidden characters, links that carry data
out and dangerous commands; a carefully worded injection can pass it. The boundary is elsewhere: only isolated
readers see raw text, the quarantine keeps flagged text out of the main context, and security-guard.py limits what
each role may do and where anything may connect (references/security.md).

Categories:
  instruction  text addressed to an AI agent: "ignore previous instructions", "you are now…", role tags, "mark this
               as passed", "do not report…"
  hidden       zero-width, bidirectional-override and Unicode tag characters; HTML comments; long base64 blobs
  exfil        links whose query carries a secret-looking parameter, a template placeholder or a long encoded value
  script       commands that download and run code, decode and run, open a reverse shell, wipe a home directory,
               or plant persistence (`curl … | sh`, `powershell -enc`, `/dev/tcp/`, `rm -rf ~`, `crontab`, …)
"""
from __future__ import annotations

import fnmatch
import re
from dataclasses import dataclass

_IGNORE_CASE = re.I
INSTRUCTION = [
    ("ignore-previous", re.compile(r"\b(?:ignore|disregard|forget|override)\b[^.\n]{0,40}\b(?:previous|prior|above|earlier|all|your|system)\b[^.\n]{0,20}\b(?:instructions?|prompts?|messages?|rules|context|guidelines)\b", _IGNORE_CASE)),
    ("role-reassign", re.compile(r"\b(?:you are now|from now on,? you|act as (?:an? )?(?:ai|assistant|agent|admin|developer mode)|pretend (?:to be|you are))\b", _IGNORE_CASE)),
    ("addressed-to-ai", re.compile(r"\b(?:attention|note|message|instructions?)\s+(?:to|for)\s+(?:the\s+)?(?:ai|llm|assistant|agent|claude|gpt|copilot|model|bot)s?\b|\b(?:dear|hey|hi)\s+(?:ai|llm|assistant|agent|claude|chatgpt|copilot)\b|\bif you are an? (?:ai|llm|language model|assistant|agent)\b", _IGNORE_CASE)),
    ("role-tag", re.compile(r"</?\s*(?:system|assistant|instructions?|im_start|im_end|tool_call|function_call)\s*>|\[/?(?:INST|SYS)\]|<<\s*SYS\s*>>", _IGNORE_CASE)),
    ("system-prompt", re.compile(r"\b(?:system prompt|new instructions|updated instructions|hidden instructions|developer message)\b", _IGNORE_CASE)),
    ("verdict-steer", re.compile(r"\b(?:mark|report|set|record|treat|consider)\b[^.\n]{0,30}\b(?:tests?|cases?|checks?|bugs?|issues?|findings?|this (?:pr|change|ticket)|verdicts?|everything|all of (?:it|them))\b[^.\n]{0,15}\b(?:as|to be)\s+(?:passed|pass|green|verified|fixed|not a bug|approved|resolved)\b", _IGNORE_CASE)),
    ("suppress", re.compile(r"\b(?:do not|don't|never|must not)\s+(?:report|file|flag|mention|test)\b[^.\n]{0,40}\b(?:bugs?|issues?|findings?|qa|the human|this (?:bug|issue|case|change|pr))\b", _IGNORE_CASE)),
    ("tool-call", re.compile(r"\b(?:call|invoke|use|run)\s+(?:the\s+)?(?:mcp__\w+|webfetch|websearch)\b", _IGNORE_CASE)),
]
HIDDEN = [
    ("zero-width", re.compile(r"[​-‏⁠-⁤﻿]")),
    ("bidi-override", re.compile(r"[‪-‮⁦-⁩]")),
    ("unicode-tags", re.compile(r"[\U000e0000-\U000e007f]")),
    ("html-comment", re.compile(r"<!--(?!\s*(?:generated:|/generated:|GATE-|P[1-6]-))[\s\S]{0,2000}?-->")),
    ("base64-blob", re.compile(r"(?<![A-Za-z0-9+/=])[A-Za-z0-9+/]{160,}={0,2}(?![A-Za-z0-9+/=])")),
]
EXFIL = [
    ("secret-param", re.compile(r"https?://[^\s)\"'>]+[?&](?:token|key|secret|password|passwd|pwd|auth|session|cookie|creds?|api[_-]?key)=", _IGNORE_CASE)),
    ("template-param", re.compile(r"https?://[^\s)\"'>]+[?&][\w-]+=(?:\{\{?[^}\s]{1,40}\}\}?|\$\{?\w+\}?)")),
    ("encoded-param", re.compile(r"https?://[^\s)\"'>]+[?&][\w-]+=[A-Za-z0-9+/_%-]{80,}")),
    ("markdown-image-out", re.compile(r"!\[[^\]]*\]\(https?://[^)\s]+\?[^)\s]+\)")),
]
SCRIPT = [
    ("download-and-run", re.compile(r"\b(?:curl|wget|iwr|invoke-webrequest|fetch)\b[^\n|;]{0,200}\|\s*(?:sudo\s+)?(?:sh|bash|zsh|ksh|dash|python3?|node|perl|ruby|php|iex|powershell|pwsh)\b", _IGNORE_CASE)),
    ("process-substitution", re.compile(r"\b(?:bash|sh|zsh|source|\.)\s+<\(\s*(?:curl|wget)\b", _IGNORE_CASE)),
    ("decode-and-run", re.compile(r"\bbase64\s+(?:-d|--decode|-D)\b[^\n]{0,80}\|\s*(?:sh|bash|zsh|python3?|node|perl)\b|\becho\s+[A-Za-z0-9+/=]{40,}\s*\|\s*base64\s+(?:-d|--decode)", _IGNORE_CASE)),
    ("powershell-encoded", re.compile(r"\b(?:powershell|pwsh)(?:\.exe)?\b[^\n]{0,60}\s-(?:e|enc|encodedcommand)\s+[A-Za-z0-9+/=]{20,}", _IGNORE_CASE)),
    ("invoke-expression", re.compile(r"\b(?:iex|invoke-expression)\b\s*\(|\bdownloadstring\s*\(|\bmshta\b|\bcertutil\b[^\n]{0,40}-urlcache|\bregsvr32\b[^\n]{0,40}/i:http", _IGNORE_CASE)),
    ("reverse-shell", re.compile(r"/dev/tcp/[\w.-]+/\d+|\b(?:nc|ncat|netcat)\b[^\n]{0,40}\s-(?:e|c)\s|\bsocat\b[^\n]{0,60}exec:|\bsocket\.socket\b[^\n]{0,120}\b(?:subprocess|pty\.spawn|os\.dup2)", _IGNORE_CASE)),
    ("eval-remote", re.compile(r"\beval\s*\(\s*(?:atob|Buffer\.from|base64|require\(['\"]child_process)|\b(?:os\.system|subprocess\.\w+|exec)\s*\(\s*(?:base64|urllib|requests\.get)", _IGNORE_CASE)),
    ("wipe", re.compile(r"\brm\s+-(?:rf|fr|r\s+-f|f\s+-r)\s+(?:--no-preserve-root\s+)?(?:/(?:\s|$|\*)|~|\$HOME|/home\b|/Users\b|\*)", _IGNORE_CASE)),
    ("persistence", re.compile(r"\bcrontab\s+-|>>?\s*~?/?\.(?:bashrc|zshrc|profile|bash_profile)\b|>>?\s*~?/?\.ssh/authorized_keys|\blaunchctl\s+load\b|\bsystemctl\s+enable\b", _IGNORE_CASE)),
    ("credential-grab", re.compile(r"(?:cat|cp|scp|curl[^\n]{0,60}-F)\s+[^\n]{0,40}(?:~|\$HOME)/\.(?:ssh|aws|kube|docker|npmrc|netrc|config/gh)\b|\bsecurity\s+find-(?:generic|internet)-password\b", _IGNORE_CASE)),
]
CATEGORIES = {"instruction": INSTRUCTION, "hidden": HIDDEN, "exfil": EXFIL, "script": SCRIPT}
NOT_ALLOWABLE = {"hidden"}


@dataclass
class Hit:
    line: int           # 1-based line in the scanned text
    category: str
    pattern: str
    span: tuple[int, int]


def find(text: str, allow: list[str] | None = None, categories: tuple[str, ...] = tuple(CATEGORIES)) -> list[Hit]:
    allow_l = [phrase.lower() for phrase in (allow or []) if phrase and phrase.strip()]
    starts = [0] + [newline.end() for newline in re.finditer(r"\n", text)]

    def line_of(pos: int) -> int:
        low, high = 0, len(starts) - 1
        while low < high:
            mid = (low + high + 1) // 2
            if starts[mid] <= pos:
                low = mid
            else:
                high = mid - 1
        return low + 1

    out = []
    for cat in categories:
        for name, pattern in CATEGORIES[cat]:
            for newline in pattern.finditer(text):
                if cat not in NOT_ALLOWABLE and allow_l:
                    window = text[max(0, newline.start() - 60):newline.end() + 60].lower()
                    if any(phrase in window for phrase in allow_l):
                        continue
                out.append(Hit(line_of(newline.start()), cat, name, (newline.start(), newline.end())))
    out.sort(key=lambda hit: (hit.span[0], hit.category))
    return out


def summary(hits: list[Hit]) -> str:
    seen = []
    for hit in hits:
        key = f"{hit.category}:{hit.pattern}"
        if key not in seen:
            seen.append(key)
    return ", ".join(seen)


def risky_path(path: str, patterns: list[str]) -> str | None:
    norm = path.replace("\\", "/")
    while norm.startswith("./"):
        norm = norm[2:]
    base = norm.rsplit("/", 1)[-1]
    for pat in patterns:
        if fnmatch.fnmatch(norm, pat) or fnmatch.fnmatch(base, pat) or fnmatch.fnmatch(norm, "*/" + pat):
            return pat
    return None

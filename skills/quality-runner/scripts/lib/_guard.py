"""The common shape of a quality-runner guard: read one event, decide, answer - and, where a guard has several
independent checks, run them as an ordered chain of rules.

A guard answers in one way everywhere (docs/event-schema.md, adapters/claude-code/normalize.py):
  stdout  {"gate": NAME, "status": pass | violation | released, "violations": [...], ...extra}
  stderr  the reason, for the human and the agent
  exit    2 when it refuses, 0 otherwise

  Verdict.allow(**extra) · Verdict.deny(message, **extra) · Verdict.release(reason, **extra) ·
  Verdict.of(code, message)                                          - what a decision returns
  answer(gate, verdict) -> exit code                                 - print it the standard way
  run_hook(cfg_arg, gate, want, decide) -> exit code                 - the hook cycle: read the event (of a kind in
                                                                       `want`), load the config for its directory,
                                                                       decide(cfg, event) -> Verdict, answer
  Rule / RuleChain                                                   - ordered, independent checks; the first rule
                                                                       that objects decides (chain of responsibility)

A new guard implements `decide(cfg, event) -> Verdict` and calls `run_hook`. A new check of an existing chain is a
`Rule` subclass added to that guard's chain - no other code changes.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import _common
import _config


@dataclass
class Verdict:
    refused: bool = False
    message: str = ""
    status: str = "pass"
    extra: dict = field(default_factory=dict)

    @classmethod
    def allow(cls, **extra) -> "Verdict":
        return cls(extra=extra)

    @classmethod
    def deny(cls, message: str, **extra) -> "Verdict":
        return cls(True, message, "violation", extra)

    @classmethod
    def release(cls, reason: str, **extra) -> "Verdict":
        """Not refused, but the human should hear why (a stop gate letting a looping turn go)."""
        return cls(False, reason, "released", extra)

    @classmethod
    def of(cls, code: int, message: str = "", **extra) -> "Verdict":
        """From the older (exit code, message) pair."""
        return cls.deny(message, **extra) if code else cls.allow(**extra)


def answer(gate: str, v: Verdict) -> int:
    out = {"gate": gate, "status": v.status, "violations": [v.message] if v.refused else []}
    if v.status == "released":
        out["reason"] = v.message
    out.update(v.extra)
    _common.emit(out)
    if v.message:
        _common.info(v.message)
    return _common.EXIT_VIOLATION if v.refused else _common.EXIT_OK


def run_hook(cfg_arg, gate: str, want: tuple[str, ...], decide) -> int:
    ev = _common.read_event(want=want)
    cfg = _config.load_for_dir(cfg_arg, ev.cwd)
    return answer(gate, decide(cfg, ev))


class Rule:
    """One independent check. `check(ctx, event)` returns the refusal message, or None to pass the event on."""
    name = "rule"

    def check(self, ctx, ev) -> str | None:          # pragma: no cover - interface
        raise NotImplementedError

    @property
    def summary(self) -> str:
        return (self.__doc__ or "").strip().splitlines()[0] if self.__doc__ else ""


class RuleChain:
    def __init__(self, rules: list[Rule]):
        names = [r.name for r in rules]
        if len(set(names)) != len(names):
            raise ValueError(f"duplicate rule names: {names}")
        self.rules = list(rules)

    def first(self, ctx, ev) -> tuple[str, str] | None:
        """(rule name, message) of the first rule that refuses, or None."""
        for r in self.rules:
            msg = r.check(ctx, ev)
            if msg:
                return r.name, msg
        return None

    def decide(self, ctx, ev) -> Verdict:
        hit = self.first(ctx, ev)
        return Verdict.deny(hit[1], rule=hit[0]) if hit else Verdict.allow()

    def describe(self) -> list[dict]:
        return [{"rule": r.name, "summary": r.summary} for r in self.rules]

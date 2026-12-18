"""Files the method writes in a project's qa root: run journals, notes, test-case files."""
from __future__ import annotations

RUNS = "qa-work/quality-runner/runs"


def run_journal(status: str = "closed", modules: str = "[orders]", platform: str = "web", body: str = "body\n",
                **front) -> str:
    """A run journal: front matter (status, modules, platform, + any extra keys) and a body."""
    lines = [f"status: {status}", f"modules: {modules}", f"platform: {platform}", *(f"{key}: {value}" for key, value in front.items())]
    return "---\n" + "\n".join(lines) + "\n---\n" + body


def front_matter(**fields) -> str:
    """`---` front matter with the fields in the order given (lists and other values written as given)."""
    return "---\n" + "".join(f"{key}: {value}\n" for key, value in fields.items()) + "---\n"


def p5_plan(session: str = "sess-1", cards: int = 3) -> str:
    """The marker Phase 5 writes into the run journal when its live plan starts."""
    return f"<!-- P5-PLAN session={session} cards={cards} -->\n"


def p5_closed(session: str = "sess-1") -> str:
    return f"<!-- P5-CLOSED session={session} -->\n"


def live_journal(session: str = "sess-1", cards: int = 3, phases: str = "[P1, P5]", closed: bool = False) -> str:
    """An in-progress run journal with Phase 5 started (and closed, if asked)."""
    return (front_matter(status="in-progress", phases=phases) + p5_plan(session, cards)
            + (p5_closed(session) if closed else ""))


def p5_card(session: str = "sess-1", number: int = 1, text: str | None = None) -> str:
    """A finished card's marker and its journal line."""
    return f"<!-- P5-CARD session={session} n={number} -->\n" + (text if text is not None else f"CARD-{number} done\n")


def p5_aborted(session: str = "sess-1", reason: str = "pack boundary") -> str:
    return f'<!-- P5-ABORTED session={session} reason="{reason}" -->\n'


def p5_dispatcher(session: str = "sess-1", number: int = 1, reason: str = "") -> str:
    """The dispatcher exception: the main session drives the device itself for card `number`, for `reason`."""
    return f'<!-- P5-DISPATCHER session={session} n={number} reason="{reason}" -->\n'


def gate_open(session: str = "sess-1") -> str:
    return f"<!-- GATE-OPEN session={session} -->\n"


def gate_closed(session: str = "sess-1") -> str:
    return f"<!-- GATE-CLOSED session={session} -->\n"


def phase5_journal(markers: list[str], status: str = "in-progress", phases: str = "[P1, P5]") -> str:
    """A run journal with a `## Phase 5` section holding these marker lines."""
    return front_matter(status=status, phases=phases) + "\n## Phase 5\n\n" + "\n".join(markers) + "\n"


def zone_run(markers: list[str], status: str = "in-progress", body: str = "") -> str:
    """A run file of a stop-gate zone (REG-*, VER-* markers)."""
    return front_matter(status=status) + f"\n{body}\n" + "\n".join(markers) + "\n"


def marker(prefix: str, kind: str, session: str = "sess-1", **fields) -> str:
    """`<!-- <PREFIX>-<KIND> session=<id> key=value ... -->` (a quoted value is written as given)."""
    return f"<!-- {prefix}-{kind} session={session}" + "".join(f" {key}={value}" for key, value in fields.items()) + " -->"

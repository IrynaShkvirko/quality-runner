"""Gate reports as a phase writes them in chat (checked by check-gate-report.py)."""
from __future__ import annotations

FINDINGS = "**Conclusion:** ok.\n\n| What we found | Why it matters |\n|---|---|\n| a | b |\n\n"


def gate_report(heading: str, figures: str, decision: str, footer: list[str] | tuple = (), details: str = "Details: note §3",
                heading_gap: str = "", details_gap: str = "") -> str:
    """`heading` (e.g. "## P2 · Rules — x"), the figures line, conclusion and findings table, the decision, the footer
    lines (Context freshness / Tokens / Security / ...), then the Details line. The gaps are extra blank text after the
    heading and before Details."""
    return (f"{heading}\n{heading_gap}{figures}\n\n{FINDINGS}{decision}\n\n" + "".join(f"{line}\n" for line in footer)
            + f"{details_gap}{details}\n")


def p6_report(extra_lines: list[str] | tuple = (), phase: str = "P6", heading: str = "## P6 · Report — x") -> str:
    """A Phase 6 report (or the same body under another heading) with its standard footer, plus extra lines."""
    return gate_report(heading, "`2 bugs → 2 tickets`", "**Decision:**\n1. File a? *I recommend yes.*",
                       ["Context freshness: unchanged since 2026-12-11T17:40Z", f"Tokens: {phase} 0.96M · run 12.10M",
                        "Security: quarantined 0 · code suspects 0", *extra_lines],
                       details="Details: note §6", heading_gap="\n")

"""Size of the skill's instruction files against the limits in tests/data/skill-size/limits.json."""
from __future__ import annotations

from pathlib import Path

SLACK = 200       # words a file may be under its limit before the limit has to come down


def measured(skill: Path) -> list[str]:
    """SKILL.md and every Markdown file of phases/ and references/, as paths from the skill root."""
    found = [skill / "SKILL.md", *(skill / "phases").rglob("*.md"), *(skill / "references").rglob("*.md")]
    return sorted(path.relative_to(skill).as_posix() for path in found if path.is_file())


def problems(skill: Path, limits: dict) -> list[str]:
    out, words, files = [], limits.get("words", {}), measured(skill)
    for name in files:
        count = len((skill / name).read_text(encoding="utf-8").split())
        if name not in words:
            out.append(f"{name}: {count} words and no limit")
        elif count > words[name]:
            out.append(f"{name}: {count} words, over its limit of {words[name]}")
        elif words[name] - count > SLACK:
            out.append(f"{name}: {count} words, more than {SLACK} under its limit of {words[name]}: lower the limit")
    out += [f"{name}: has a limit but no file" for name in sorted(set(words) - set(files))]
    for name, limit in limits.get("lines", {}).items():
        path = skill / name
        count = len(path.read_text(encoding="utf-8").splitlines()) if path.is_file() else 0
        if count > limit:
            out.append(f"{name}: {count} lines, over its limit of {limit}")
    return out

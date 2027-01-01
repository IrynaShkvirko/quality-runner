"""The separate git worktree generated tests are written in, and what may be written there.

The product's working copy is never switched: tests go into a worktree on their own branch, under
``<project>/.worktrees/``. Each worktree has a record in the machine-local state (``_paths.state("automation")``), so
the security guard knows it from any directory and the agent cannot widen it by editing a project file.

A record's ``writable`` lists paths relative to the worktree: the test folder; when tests live at the repository root,
the top folders of the planned test files (a planned file at the root is listed by itself).
"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
from pathlib import Path, PurePosixPath

import _common
import _paths

FOLDER = ".worktrees"


def state_dir() -> Path:
    return _paths.state("automation")


def git(repository: Path, *arguments: str) -> str:
    done = subprocess.run(["git", "-C", str(repository), *arguments], capture_output=True, text=True, check=False)
    if done.returncode:
        raise _common.InputError(f"git {' '.join(arguments)} in {repository}: {done.stderr.strip()}")
    return done.stdout


def _resolves(repository: Path, ref: str) -> bool:
    return subprocess.run(["git", "-C", str(repository), "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}"],
                          capture_output=True, check=False).returncode == 0


def writable_paths(folder: str, test_files: list[str]) -> list[str]:
    if folder != ".":
        return [folder]
    return sorted({PurePosixPath(name).parts[0] for name in test_files})


def records() -> list[dict]:
    out = []
    for path in sorted(state_dir().glob("*.json")):
        try:
            out.append(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            continue
    return out


def path_of(root: Path, feature: str) -> Path:
    return root.resolve() / FOLDER / _common.slug(feature, unicode=True)


def find(root: Path, feature: str) -> dict | None:
    wanted = str(path_of(root, feature))
    return next((record for record in records() if record["worktree"] == wanted), None)


def containing(path: Path) -> dict | None:
    """The record of the worktree that ``path`` (resolved) is in."""
    return next((record for record in records() if path.is_relative_to(record["worktree"])), None)


def may_write(record: dict, path: Path) -> bool:
    relative = path.relative_to(record["worktree"])
    return any(relative.is_relative_to(prefix) for prefix in record["writable"])


def _exclude(worktree_parent: Path) -> None:
    """Keep ``.worktrees/`` out of `git status` of a repository that holds it, without touching a committed file."""
    done = subprocess.run(["git", "-C", str(worktree_parent.parent), "rev-parse", "--git-path", "info/exclude"],
                          capture_output=True, text=True, check=False)
    if done.returncode:
        return
    exclude = worktree_parent.parent / done.stdout.strip()
    text = exclude.read_text(encoding="utf-8") if exclude.is_file() else ""
    if f"/{FOLDER}/" not in text.split("\n") and f"{FOLDER}/" not in text.split("\n"):
        exclude.parent.mkdir(parents=True, exist_ok=True)
        exclude.write_text(text + ("" if text.endswith("\n") or not text else "\n") + f"{FOLDER}/\n", encoding="utf-8")


def create(root: Path, feature: str, repository: Path, branch: str, base_refs: tuple[str, ...],
           writable: list[str], named_base: bool = False) -> tuple[dict, bool]:
    """(record, whether the worktree is new). A second call keeps the worktree and refreshes what is writable."""
    worktree = path_of(root, feature)
    git(repository, "check-ref-format", "--branch", branch)
    new = not (worktree / ".git").exists()
    if new:
        base = next((ref for ref in base_refs if _resolves(repository, ref)), None)
        if not base and named_base:
            raise _common.InputError(f"the plan's base `{base_refs[0]}` is not a branch of {repository}")
        base = base or git(repository, "rev-parse", "HEAD").strip()
        worktree.parent.mkdir(parents=True, exist_ok=True)
        _exclude(worktree.parent)
        if _resolves(repository, f"refs/heads/{branch}"):
            git(repository, "worktree", "add", str(worktree), branch)
        else:
            git(repository, "worktree", "add", "--no-track", "-b", branch, str(worktree), base)
    else:
        current = git(worktree, "branch", "--show-current").strip()
        if current != branch:
            raise _common.InputError(f"{worktree} is on `{current}`, the plan names `{branch}`")
        old = find(root, feature)
        if not old:
            raise _common.InputError(f"{worktree} exists but has no record here: remove it with `git worktree remove`")
        base = old["base"]
    record = {"worktree": str(worktree), "feature": feature, "branch": branch, "base": base, "writable": writable}
    state_dir().mkdir(parents=True, exist_ok=True)
    name = hashlib.sha256(str(worktree).encode()).hexdigest()[:16]
    (state_dir() / f"{name}.json").write_text(json.dumps(record, indent=1), encoding="utf-8")
    return record, new


def changed_files(record: dict) -> list[str]:
    """Every path the branch or the worktree differs in from where it left the base: committed, staged, unstaged
    and untracked."""
    worktree = Path(record["worktree"])
    base = git(worktree, "merge-base", record["base"], "HEAD").strip()
    listed = ["diff", "--name-only", "--no-renames", "-z"]
    out: list[str] = []
    for arguments in ([*listed, base], [*listed, base, "HEAD"], [*listed, "--cached", base],
                      ["ls-files", "--others", "--exclude-standard", "-z"]):
        out += git(worktree, *arguments).split("\0")
    return sorted({name for name in out if name})


def added_lines(record: dict, name: str) -> set[int] | None:
    """The line numbers of ``name`` that are new since the branch left the base; None for an untracked file."""
    worktree = Path(record["worktree"])
    if not git(worktree, "ls-files", "--", name).strip():
        return None
    base = git(worktree, "merge-base", record["base"], "HEAD").strip()
    out: set[int] = set()
    for start, count in re.findall(r"^@@ -\S+ \+(\d+)(?:,(\d+))? @@", git(worktree, "diff", "-U0", base, "--", name), re.M):
        out.update(range(int(start), int(start) + int(count or 1)))
    return out


def _blob(top: Path, name: str) -> str:
    """The id git gives the file as it is on disk; empty when it is not there."""
    return git(top, "hash-object", "--", name).strip() if (top / name).is_file() else ""


def _top(folder: Path) -> Path | None:
    if not folder.is_dir():
        return None
    done = subprocess.run(["git", "-C", str(folder), "rev-parse", "--show-toplevel"], capture_output=True, text=True,
                          check=False)
    return None if done.returncode else Path(done.stdout.strip()).resolve()


def _same_repository(first: Path, second: Path) -> bool:
    common = ["rev-parse", "--path-format=absolute", "--git-common-dir"]
    return git(first, *common) == git(second, *common)


def local_changes(record: dict, checkouts: list[Path], leave_out: list[Path]) -> list[dict]:
    """The files in ``checkouts`` that differ from what the tests' branch holds. An app run from those working copies
    saw them; a pull request of the tests does not carry them. In a repository other than the tests' own, "differs"
    means not committed.

    Each row is {"checkout", "file", "blob"}; ``blob`` is empty for a deleted file."""
    worktree = Path(record["worktree"])
    out = []
    for top in sorted({top for top in map(_top, checkouts) if top}):
        base = git(worktree, "merge-base", record["base"], "HEAD").strip() if _same_repository(top, worktree) else "HEAD"
        changed = git(top, "diff", "--name-only", "--no-renames", "-z", base, "--").split("\0")
        untracked = git(top, "ls-files", "--others", "--exclude-standard", "-z").split("\0")
        changed += [name for name in untracked if not name.endswith("/")
                    and not any(part.startswith(".") for part in PurePosixPath(name).parts)]
        out += [{"checkout": str(top), "file": name, "blob": _blob(top, name)}
                for name in sorted({name for name in changed if name})
                if not any((top / name).is_relative_to(path) for path in leave_out)]
    return out


def _held(repository: Path, ref: str) -> dict[str, str]:
    held = {}
    for entry in git(repository, "ls-tree", "-r", "-z", "--full-tree", ref).split("\0"):
        if entry:
            details, name = entry.split("\t", 1)
            held[name] = details.split()[2]
    return held


def not_on(changes: list[dict], worktree: Path, ref: str) -> list[str]:
    """The files of ``local_changes`` still missing as they were run: from ``ref`` for the tests' repository, from the
    last commit for another one, whose files are named with its folder."""
    out = []
    held: dict[str, dict[str, str]] = {}
    for row in changes:
        top = Path(row["checkout"])
        own = _same_repository(top, worktree)
        if row["checkout"] not in held:
            held[row["checkout"]] = _held(worktree, ref) if own else _held(top, "HEAD")
        if held[row["checkout"]].get(row["file"], "") != row["blob"]:
            out.append(row["file"] if own else f"{top.name}/{row['file']}")
    return out

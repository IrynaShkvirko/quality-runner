#!/usr/bin/env python3
"""Reconcile "the task's commits ↔ the Phase 1 map".

WHY. `anchors-check.py` checks the completeness of what the map itself named; it cannot see a surface the map did not
mention at all. The commits with which the developer built the feature are an independent list of what the feature
touched. A file from those commits that the map does not mention is a candidate for a gap. A candidate, not a
verdict: styles, barrels (`index.ts`), types and tests legitimately stay outside the map — so they are reported as a
SEPARATE group, not mixed with code.

WHERE THE COMMITS COME FROM. `--ticket ID` -> `git log --grep` in every repository of `[[repos.list]]` with a role of
backend, frontend or mobile (commits whose message carries the id; the id must start with `tracker.prefix` when one
is configured). `--range REPO:BASE..HEAD` adds the commits of a range (a pull request: its base and head,
`git log --no-merges BASE..HEAD`). `--commit REPO:SHA` adds one by hand (a fix with no id in its message, a sub-task); REPO is a `name`
from `[[repos.list]]`. Weak for old code with no task — then there are 0 commits and the script says "no verdict",
not "complete".

WHEN A FILE IS "MENTIONED". The note contains the last two segments of its path (`reportDialog/index.tsx`), or its
name if that is not generic (`index`, `types`, `styles`, `constants`, `utils`, `helpers`), or the file's directory
with `/**` or `/` in backticks.

HISTORY. Each repository's `history` in `[[repos.list]]` is honoured and said in the output: `snapshot` — no git
history, its ticket commits are not searched; `shallow` — a shallow clone, commits older than the cut (its date is
printed) are not seen, so "0 commits" or "outside the slice" near the cut may be wrong. A clone that is shallow while
the config says `full` is reported too (the config is wrong). The JSON carries the lines as `history_limits`.

SLICE. `--slice REPO:SHA` — commits NOT contained in the slice (`git merge-base --is-ancestor`) are listed apart: their
code is not on the environment yet, and writing it into the map would describe the future. Without `--slice` the
summary says so.
EXCLUSION. A note line "Excluded: `path or dir` — reason" counts the file as excluded; without a reason it does not,
and a mention in such a line does not make the file "mentioned".

  task-commits-check.py --note NOTE.md [--ticket ID ...] [--range REPO:BASE..HEAD ...] [--commit REPO:SHA ...]
                        [--slice REPO:SHA ...] [--json]

--json is accepted for compatibility: stdout is always one JSON document (with all file rows).

Exit codes: 0 no unmentioned code · 2 unmentioned code or a scope-boundary conflict (listed) · 3 config missing,
`repos.list` empty, or an unknown REPO name · 4 no verdict possible: 0 task commits, all commits outside the slice,
the note missing, or a git failure · 64 usage error.
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), os.pardir, "lib"))  # shared modules: scripts/lib
import _common  # noqa: E402
import _config  # noqa: E402

GATE = "task-commits-check"
GENERIC = {"index", "types", "styles", "constants", "utils", "helpers", "hooks", "config", "schema"}
LOW = re.compile(r"(^|/)(styles?|types?)\.(ts|tsx|js)$|\.(test|spec|stories)\.|(^|/)index\.(ts|js)$|\.(snap|md|json|svg|png)$", re.I)
ROLES = ("backend", "frontend", "mobile")
HISTORY = ("full", "shallow", "snapshot")
# A reason after the path in an exclusion line.
REASON = re.compile(r"\s[—–-]\s|\bbecause\b|\breason\b|\bdue to\b", re.I)
EXCL = re.compile(r"\bexclu(?:ded?|sion)\b", re.I)

# Lines by which the note moves part of the feature out of scope.
SCOPE_OUT = re.compile(r"touched-shallow|out[\s-]of[\s-]scope|outside\s+(?:the\s+)?(?:scope|delta|run)|separate\s+run"
                       r"|adjacent|not\s+in\s+scope", re.I)
# Generic directory and file names — a match on them says nothing.
GENERIC_SEG = {"index", "styles", "types", "columns", "constants", "utils", "helpers", "hooks", "pages", "report",
               "reports", "inputs", "components", "componentsv2", "apps", "src", "web", "mobile", "packages", "api",
               "ui", "docs", "tests", "test", "shared", "common", "lib", "graphql", "queries"}


class Repos:
    """The `[[repos.list]]` entries usable for commit lookup."""

    def __init__(self, cfg: _config.Config):
        raw = cfg.get("repos.list") or []
        if not isinstance(raw, list) or not raw:
            raise _config.ConfigError("repos.list is empty: declare the repositories as [[repos.list]] tables "
                                      "(name, path, role) in quality-runner.toml")
        self.by_name, self.history = {}, {}
        for repo in raw:
            if isinstance(repo, dict) and repo.get("name"):
                self.by_name[str(repo["name"])] = (repo, cfg.abs(str(repo.get("path") or repo["name"])))
                history = str(repo.get("history") or "full").strip().lower()
                if history not in HISTORY:
                    raise _config.ConfigError(f"repos.list {repo['name']!r}: history = {history!r}; expected one of "
                                              f"{', '.join(HISTORY)}")
                self.history[str(repo["name"])] = history
        if not self.by_name:
            raise _config.ConfigError("repos.list entries need a `name` (and `path`, `role`)")
        self.lookup = [name for name, (repo, _) in self.by_name.items() if str(repo.get("role", "")).lower() in ROLES]
        if not self.lookup:
            raise _config.ConfigError("repos.list has no repository with role backend, frontend or mobile")

    def path(self, name: str) -> Path:
        if name not in self.by_name:
            raise _config.ConfigError(f"unknown repository {name!r}: known names are {', '.join(self.by_name)}")
        return self.by_name[name][1]


def git(repo: Path, *args):
    try:
        completed = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=120)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise _common.InputError(f"git failure in {repo}: {error}") from error
    return completed.returncode, completed.stdout, completed.stderr


def history_limits(repos: Repos, names):
    """One line per repository whose history limits what this check can see (declared or detected)."""
    lines = []
    for name in names:
        declared = repos.history[name]
        if declared == "snapshot":
            lines.append(f"{name}: history = snapshot — no git history; its ticket commits are not searched")
            continue
        code, stdout, _ = git(repos.path(name), "rev-parse", "--is-shallow-repository")
        if code != 0 or stdout.strip() != "true":
            if declared == "shallow":
                lines.append(f"{name}: history = shallow in the config, but the clone is not shallow (or not a git "
                             "repository) — check repos.list")
            continue
        code, stdout, _ = git(repos.path(name), "log", "--all", "--max-parents=0", "--format=%cs")
        cut = min(stdout.split()) if code == 0 and stdout.split() else "unknown"
        head = (f"{name}: shallow clone, history cut at {cut}" if declared == "shallow" else
                f"{name}: history = full in the config, but the clone is SHALLOW (cut at {cut}) — fix repos.list")
        lines.append(head + "; commits older than the cut are not seen, so '0 commits' or 'outside the slice' near "
                     "the cut may be wrong")
    return lines


def ticket_commits(repos: Repos, tid: str):
    out = []
    pat = rf"(^|[^A-Za-z0-9-]){re.escape(tid)}([^0-9]|$)"
    for name in repos.lookup:
        if repos.history[name] == "snapshot":
            continue
        code, stdout, stderr = git(repos.path(name), "log", "--all", "-E", "-i", f"--grep={pat}", "--format=%H")
        if code != 0:
            raise _common.InputError(f"git log in repository {name!r} ({repos.path(name)}) for {tid}: {stderr.strip()}")
        out += [(name, line.strip()) for line in stdout.splitlines() if re.fullmatch(r"[0-9a-f]{7,40}", line.strip())]
    return out


def range_commits(repos: Repos, repo: str, rng: str):
    """Commits of BASE..HEAD in one repository (a pull request), without merge commits."""
    if ".." not in rng or rng.startswith("..") or rng.endswith(".."):
        raise _common.UsageError(f"--range expects REPO:BASE..HEAD, got {repo}:{rng}")
    code, stdout, stderr = git(repos.path(repo), "log", "--no-merges", "--format=%H", rng)
    if code != 0:
        raise _common.InputError(f"git log in repository {repo!r} for {rng}: {stderr.strip()} (fetch the PR first: "
                                 f"git fetch origin pull/<n>/head)")
    return [(repo, line.strip()) for line in stdout.splitlines() if re.fullmatch(r"[0-9a-f]{7,40}", line.strip())]


def in_slice(repos: Repos, repo: str, sha: str, slice_sha: str) -> bool:
    code, _stdout, stderr = git(repos.path(repo), "merge-base", "--is-ancestor", sha, slice_sha)
    if code == 0:
        return True
    if code == 1:
        return False
    raise _common.InputError(f"git merge-base in {repo!r} for {sha} vs {slice_sha}: {stderr.strip()}")


def changed(repos: Repos, repo: str, sha: str):
    code, stdout, stderr = git(repos.path(repo), "show", "--name-status", "--format=", "-M", sha)
    if code != 0:
        raise _common.InputError(f"git show in {repo!r} for {sha}: {stderr.strip()}")
    rows = []
    for line in stdout.splitlines():
        parts = line.split("\t")
        if len(parts) >= 2 and re.match(r"^[AMDR]", parts[0]):
            rows.append((parts[0][0], parts[-1]))
    return rows


def mentioned(path, note):
    segs = path.split("/")
    if "/".join(segs[-2:]) in note:
        return True
    stem = os.path.splitext(segs[-1])[0]
    if stem.lower() not in GENERIC and re.search(rf"(?<![\w-]){re.escape(segs[-1])}", note):
        return True
    for i in range(len(segs) - 1, 0, -1):          # the file's directory in backticks: `dir/**` or `dir/`
        parent = segs[i - 1]
        if re.search(rf"`[^`]*{re.escape(parent)}/(\*\*)?`", note):
            return True
    return False


def _norm(text):
    return re.sub(r"[^a-z0-9]", "", text.lower())


def scope_out_tokens(note):
    """What the note moves out of scope, as code names. The WHOLE item with the marker is taken — from its start (the
    list of the excluded can sit a line above the marker) to the end of its continuation lines. Tokens: a backtick
    path -> the last two raw segments (so a mobile dir does not match a web one of the same name); a bare name
    (backtick or CamelCase >= 5 chars) -> one segment. Returns (tokens, number of marker items)."""
    lines, out, n_blocks = note.splitlines(), {}, 0
    i = 0
    while i < len(lines):
        if not SCOPE_OUT.search(lines[i]):
            i += 1
            continue
        n_blocks += 1
        start, stop = i, i + 1
        if not lines[i].lstrip().startswith("|"):       # a table row is a block of its own
            while start > 0 and lines[start].strip() and not re.match(r"^\s*(-\s|\*\*|#|\|)", lines[start]):
                start -= 1                                                      # back to the start of the item
            while stop < len(lines) and re.match(r"^\s{2,}[^-\s|]", lines[stop]):  # continuation of the item
                stop += 1
        text = " ".join(lines[start:stop])
        for tick in re.findall(r"`([^`]+)`", text):
            # Scope/depth markers in backticks (`touched-shallow`, `owned-deep`) are not code names.
            if SCOPE_OUT.search(tick) or re.fullmatch(r"\s*(owned|touched)-(deep|shallow)\s*", tick):
                continue
            path_part = re.sub(r"\.\w+$", "", tick.split(":")[0].strip())
            raw = [_norm(part) for part in re.split(r"[/\s]+", path_part) if _norm(part)]
            segs = [part for part in raw if part not in GENERIC_SEG]
            if "/" in tick and len(raw) >= 2:
                out.setdefault(("path", tuple(raw[-2:])), (start + 1, tick))
            elif segs and len(segs[-1]) >= 5:
                out.setdefault(("seg", (segs[-1],)), (start + 1, tick))
        for word in re.findall(r"\b[A-Za-z][a-z]+(?:[A-Z][a-z0-9]+)+\b", re.sub(r"`[^`]*`", "", text)):
            key = _norm(word)
            if len(key) >= 5 and key not in GENERIC_SEG:
                out.setdefault(("seg", (key,)), (start + 1, word))
        i = stop
    return out, n_blocks


def scope_conflicts(rows, tokens):
    """Files of the task's commits that fall into the part moved out of scope (a segment or a pair of segments)."""
    hits = {}
    for row in rows:
        if row["status"] == "D":
            continue
        segs = [_norm(segment) for segment in re.split(r"[/.]", row["path"]) if _norm(segment)]
        pairs = set(zip(segs, segs[1:], strict=False))
        for (kind, key), (line_no, orig) in tokens.items():
            if (kind == "seg" and key[0] in segs) or (kind == "path" and key in pairs):
                hits.setdefault((key, line_no, orig), []).append(row)
    # A token matching a quarter or more of the task's files is the shared root of the feature, not a moved-out part.
    live = sum(1 for row in rows if row["status"] != "D") or 1
    return {key: hit_rows for key, hit_rows in hits.items() if len(hit_rows) < live / 4}


def split_repo_sha(value: str, opt: str):
    if ":" not in value:
        raise _common.UsageError(f"{opt} expects REPO:SHA, got {value!r}")
    repo, sha = value.split(":", 1)
    if sha.startswith("-"):                  # it reaches git: `--output=<file>` would write a file
        raise _common.UsageError(f"{opt} expects REPO:SHA, got an option after the colon: {value!r}")
    return repo, sha


def main(argv):
    cfg_arg, argv = _common.split_config_arg(argv)
    parser = _common.make_parser("task-commits-check.py", __doc__,
                             "task-commits-check.py --note NOTE.md [--ticket ID ...] [--range REPO:BASE..HEAD ...] [--commit REPO:SHA ...] "
                             "[--slice REPO:SHA ...] [--json] [--config FILE]")
    parser.add_argument("--note", required=True)
    parser.add_argument("--ticket", action="append", default=[], metavar="ID")
    parser.add_argument("--commit", action="append", default=[], metavar="REPO:SHA")
    parser.add_argument("--range", action="append", default=[], metavar="REPO:BASE..HEAD")
    parser.add_argument("--slice", action="append", default=[], metavar="REPO:SHA")
    parser.add_argument("--json", action="store_true", help="accepted for compatibility; stdout is always JSON")
    args = parser.parse_args(argv)
    if not (args.ticket or args.commit or args.range):
        raise _common.UsageError("give at least one --ticket, --range or --commit")
    cfg = _config.load(cfg_arg)
    prefix = cfg.value("tracker.prefix") or ""
    if prefix:
        for ticket in args.ticket:
            if not ticket.startswith(prefix):
                raise _common.UsageError(f"ticket {ticket!r} does not start with tracker.prefix {prefix!r}")
    repos = Repos(cfg)
    commits = [split_repo_sha(commit, "--commit") for commit in args.commit]
    slices = dict(split_repo_sha(slice_arg, "--slice") for slice_arg in args.slice)
    for repo_name, _ in list(commits) + [(name, None) for name in slices]:
        repos.path(repo_name)                                # unknown repository name -> config error
    raw = _common.read_text(args.note, "note")
    # Exclusion lines ("Excluded: `path` — reason") are kept apart: a mention there is not "covered".
    excl_lines = [line for line in raw.splitlines() if EXCL.search(line)]
    excl_ok = "\n".join(line for line in excl_lines if REASON.search(re.sub(r"`[^`]*`", "", line)))
    note = "\n".join(line for line in raw.splitlines() if line not in excl_lines)
    limits = history_limits(repos, list(dict.fromkeys(repos.lookup + [repo for repo, _ in commits] + list(slices))))
    for line in limits:
        _common.info(f"  history: {line}")
    if args.ticket and all(repos.history[name] == "snapshot" for name in repos.lookup) and not commits:
        raise _common.InputError("every repository is history = snapshot: ticket commits cannot be searched — there is "
                                 "no verdict (give --commit REPO:SHA by hand, or check the map against the task by hand)")
    for range_arg in args.range:
        commits += range_commits(repos, *split_repo_sha(range_arg, "--range"))
    for ticket in args.ticket:
        commits += ticket_commits(repos, ticket)
    commits = list(dict.fromkeys(commits))
    if not commits:
        raise _common.InputError(f"no task commits found ({', '.join(args.ticket) or 'none given'}) — there is no verdict "
                                 "(which is not 'complete')" + (f"; history limits: {' | '.join(limits)}" if limits else ""))
    # A commit not on the slice describes the future relative to the map — its files are not a gap of the map.
    off_slice = [(repo, sha) for repo, sha in commits if repo in slices and not in_slice(repos, repo, sha, slices[repo])]
    commits = [commit for commit in commits if commit not in off_slice]
    if not commits:
        raise _common.InputError("all task commits are outside the slice "
                                 f"({', '.join(f'{repo}:{sha[:8]}' for repo, sha in off_slice)}) — the feature is not on the slice yet; "
                                 "there is no verdict" + (f"; history limits: {' | '.join(limits)}" if limits else ""))

    # One row per file: a file changed by several commits is one candidate. The status is the last commit's.
    by_path = {}
    for repo, sha in commits:
        for status, path in changed(repos, repo, sha):
            row = by_path.setdefault((repo, path), {"repo": repo, "path": path, "shas": [], "low": bool(LOW.search(path)),
                                                  "mentioned": mentioned(path, note),
                                                  "excluded": bool(excl_ok) and mentioned(path, excl_ok)})
            row["shas"].append(sha)
            row["status"] = status
            row["sha"] = sha
    rows = list(by_path.values())
    live = [row for row in rows if row["status"] != "D"]
    deleted = [row for row in rows if row["status"] == "D"]
    excluded = [row for row in live if not row["mentioned"] and row["excluded"]]
    code_miss = [row for row in live if not row["mentioned"] and not row["excluded"] and not row["low"]]
    low_miss = [row for row in live if not row["mentioned"] and not row["excluded"] and row["low"]]

    fmt = lambda commit_list: ", ".join(f"{repo}:{sha[:8]}" for repo, sha in commit_list)
    _common.info(f"source: note {args.note} · commits {fmt(commits)}" + (f" (from {', '.join(args.ticket)})" if args.ticket else "")
                 + f" · slice {fmt(slices.items()) or 'NOT given — commits not checked against a slice'}")
    if off_slice:
        _common.info(f"  outside the slice (not a map gap — the code is not on the environment yet): {fmt(off_slice)}")
    _common.info(f"  files changed/added: {len(live)} · mentioned in map {sum(row['mentioned'] for row in live)}"
                 + (f" · excluded with reason {len(excluded)}" if excluded else "")
                 + f" · not mentioned: code {len(code_miss)}, styles/types/barrels/tests {len(low_miss)}")
    for row in code_miss:
        _common.info(f"      ✗ {row['repo']}/{row['path']}  ({row['status']}, {', '.join(sha[:8] for sha in row['shas'])})")
    if low_miss:
        _common.info(f"      (low risk, not mentioned: {len(low_miss)} — "
                     f"{', '.join(os.path.basename(row['path']) for row in low_miss[:12])}{' …' if len(low_miss) > 12 else ''})")
    if deleted:
        deleted_mentioned = sum(row["mentioned"] for row in deleted)
        _common.info(f"  deleted by the commits: {len(deleted)} (mentioned in the map {deleted_mentioned}) — the predecessor of a port, "
                     "a source of legacy rules")
    # Scope boundary: the task's commits touched (especially CREATED) code that the note moves out of scope. This is
    # evidence against the boundary, not a gap in an anchor.
    tokens, n_blocks = scope_out_tokens(raw)
    conflicts = scope_conflicts(rows, tokens)
    if n_blocks and not tokens:
        _common.info(f"  ! SCOPE BOUNDARY is described without code names ({n_blocks} item(s) with 'touched-shallow / out of "
                     "scope'): cannot be checked against the commits — name the moved-out dirs/components in backticks")
    elif n_blocks and not conflicts:
        _common.info(f"  scope boundary: {n_blocks} item(s), {len(tokens)} names — no overlap with the task's files")
    viol = [f"unmentioned code: {row['repo']}/{row['path']}" for row in code_miss]
    if conflicts:
        _common.info(f"  ! SCOPE BOUNDARY: the task's commits touched {len(conflicts)} part(s) that the note moves out of "
                     "scope — check the boundary before excluding:")
        for (_kind, line_no, orig), hit_rows in sorted(conflicts.items(), key=lambda item: item[0][1]):
            added = [row for row in hit_rows if row["status"] == "A"]
            _common.info(f"      · '{orig}' (note, line {line_no}): the task {'CREATED ' + str(len(added)) + ', ' if added else ''}"
                         f"changed {len(hit_rows) - len(added)} file(s) — {', '.join(os.path.basename(row['path']) for row in hit_rows[:4])}"
                         f"{' …' if len(hit_rows) > 4 else ''}")
            viol.append(f"scope boundary conflict: '{orig}' (note line {line_no}) vs {len(hit_rows)} file(s) of the task")
    _common.emit({"gate": GATE, "status": "violation" if viol else "pass", "violations": viol,
                  "commits": commits, "off_slice": off_slice, "files": rows, "history_limits": limits,
                  "counts": {"live": len(live), "mentioned": sum(row["mentioned"] for row in live),
                             "excluded": len(excluded), "code_unmentioned": len(code_miss),
                             "low_unmentioned": len(low_miss), "deleted": len(deleted)}})
    return _common.EXIT_VIOLATION if viol else _common.EXIT_OK


if __name__ == "__main__":
    _common.run(main)

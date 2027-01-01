# L3 example: check run artifacts in CI

[`quality-runner-checks.yml`](quality-runner-checks.yml) is a GitHub Actions workflow for **your** QA repository
(the one with `quality-runner.toml` and the committed notes, test cases and run journals). It checks out the package at
a pinned tag and runs the artifact checks on every pull request. Exit code `2` means a gate violation; the reason is
on stderr and in the JSON on stdout.

1. Copy the file to `.github/workflows/` of your QA repository.
2. Set `ref:` to the package version you use (`v0.4.0` or later).
3. Drop the checks you do not need. `check-tc-tags.py` needs your filled-in tag dictionary (`qa.tags`); it fails on
   the unfilled template.

The scripts find `quality-runner.toml` by searching from the current directory upward, so run them from the repository
root (or pass `--config <file>`). They need Python 3.12+ and nothing else.

Not in this example: `check-tc-verdicts.py FILE` (closes Phase 5; add it for test-case files whose run has reached
Phase 6) and `task-commits-check.py` (needs the product repositories and their history). Other CI systems run the same
command lines.

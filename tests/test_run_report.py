"""run-report.py: the shareable run report — numbers from the artifacts, written sections, publish targets."""
import json

from factories.journal import row, write_rows
from factories.usage import usage_of
from helpers import data_text, replaced

PRICING = ('\n[pricing]\nas_of = "2026-12-01"\n[pricing.models.opus]\ninput = 5\n'
           'output = 25\ncache_write = 6.25\ncache_read = 0.5\n')


def opus_turn(ts, tokens):
    return row("turn", ts, "s1", usage=usage_of("claude-opus-5-6", tokens, tokens))


def test_build_counts_every_case_from_the_artifacts(report_project):
    code, _, err = report_project.run("build")
    result = report_project.result()
    cases = result["cases"]
    text = report_project.report.read_text()

    assert code == 0, err
    assert result["schema"] == "quality-runner/run-report@1"
    assert result["key"] == "demo/orders/PROJ-12/2026-12-11-web"
    assert (cases["total"], cases["live"]["passed"], cases["live"]["failed"], cases["live"]["blocked"],
            cases["static_only"], cases["deferred"], cases["no_verdict"]) == (6, 1, 1, 1, 1, 1, 1)
    assert result["bugs"] == [{"finding": "BUG-1", "title": "Two orders can get the same name", "ticket": "PROJ-130",
                               "status": "created"}]
    assert result["duplicates"] == [{"finding": "BUG-2", "of": "PROJ-77"}]
    assert result["context"]["gaps"] == "Context gaps: no context file"
    assert "No verdict: 1 (TC-1.5)" in text
    assert "{write the summary" in text


def test_check_needs_the_written_sections(report_project):
    report_project.run("build")
    code, _, err = report_project.run("check")

    assert code == 2
    assert "`## Summary` is not written" in err
    assert "`## Risks and open questions` is not written" in err


def test_check_passes_and_fills_the_json(report_project):
    report_project.build_and_write()
    code, _, err = report_project.run("check")
    result = report_project.result()

    assert code == 0, err
    assert result["summary"].startswith("Renaming works")
    assert "CRM sync" in result["risks"]


def test_an_edited_number_is_refused(report_project):
    report_project.build_and_write()
    report_project.report.write_text(replaced(report_project.report.read_text(), ("| 6 | 1 | 1 |", "| 6 | 2 | 0 |")))
    code, _, err = report_project.run("check")

    assert code == 2
    assert "`numbers` differs from the artifacts" in err


def test_jargon_is_refused(report_project):
    report_project.build_and_write()
    report_project.report.write_text(
        replaced(
            report_project.report.read_text(), ("Renaming works", "static-pass at src/routes.py:12, renaming works")
        )
    )
    code, _, err = report_project.run("check")

    assert code == 2
    assert "code address" in err
    assert "method jargon" in err


def test_rebuild_keeps_the_written_sections_and_refreshes_numbers(report_project):
    report_project.build_and_write()
    report_project.cases_file.write_text(
        replaced(
            data_text("run-report/test-cases.md"),
            ("### TC-1.5 Viewer cannot rename\n", "### TC-1.5 Viewer cannot rename\n**Live verdict:** ✅ ok\n"),
        )
    )
    code, _, _ = report_project.run("build")
    text = report_project.report.read_text()

    assert code == 0
    assert "Renaming works for managers" in text
    assert "No verdict: 0" in text
    assert report_project.run("check")[0] == 0


def test_usage_block_from_the_event_file_and_check_recounts_the_same_rows(report_project):
    write_rows(
        report_project.events_file,
        [opus_turn("2026-12-11T10:00:00Z", 500_000), opus_turn("2026-12-11T11:00:00Z", 500_000)],
    )
    config = report_project.root / "quality-runner.toml"
    config.write_text(config.read_text() + PRICING)
    report_project.build_and_write()
    usage = report_project.result()["usage"]
    text = report_project.report.read_text()
    with report_project.events_file.open("a") as handle:  # the run goes on after the build: check counts the same rows
        handle.write(json.dumps(opus_turn("2026-12-11T12:00:00Z", 1_000_000)) + "\n")
    code, _, err = report_project.run("check")

    assert (usage["tokens"]["total"], usage["api_equivalent_cost"], usage["recorded_up_to"]) == (
        2_000_000,
        30.0,
        "2026-12-11T11:00:00Z",
    )
    assert "| 2.00M | 1.00M | 1.00M | 0 | 0 | 0 | $30.00 |" in text
    assert "not a bill" in text
    assert code == 0, err


def test_usage_not_recorded_without_an_event_file(report_project):
    report_project.run("build")

    assert "Tokens: not recorded — no event file" in report_project.report.read_text()
    assert not report_project.result()["usage"]["recorded"]


def test_publish_runs_the_command_and_returns_the_url(report_project):
    report_project.build_and_write()
    report_project.run("check")
    dry_code, dry, dry_err = report_project.run("publish", "--target", "store", "--dry-run")
    code, out, err = report_project.run("publish", "--target", "store")

    assert dry_code == 0, dry_err
    assert json.loads(dry)["dry_run"]
    assert code == 0, err
    assert json.loads(out)["url"] == "https://store.test/demo/orders/PROJ-12/2026-12-11-web"


def test_publish_to_an_unknown_target_is_a_config_error(report_project):
    assert report_project.run("publish", "--target", "nope")[0] == 3


def test_a_bug_without_a_ticket_so_far_is_listed(report_project):
    writes = report_project.root / "qa-work" / "writes" / "PROJ-12.md"
    writes.write_text("## Duplicate search\n\n| Finding | Query | Results | Opened | Decision |\n|---|---|---|---|---|\n"
                      "| BUG-3 | q | 0 | — | new-bug |\n\n## Bugs\n\n| Finding | Title | Ticket |\n|---|---|---|\n")
    writes.with_suffix(".drafts.md").write_text("# Drafts\n\n## BUG-3 · The name is cut\n\nText\n")

    report_project.run("build")

    assert report_project.result()["bugs"] == [
        {"finding": "BUG-3", "title": "The name is cut", "ticket": "—", "status": "waiting for approval"}]
    assert "No new bugs" not in report_project.report.read_text()

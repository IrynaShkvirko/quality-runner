"""The read-only API over a recorded run in qa-work/: runs, events, documents, and nothing outside them."""
import json

import _runs
import pytest
from _api import respond
from factories.qa_files import RUNS, run_journal
from helpers import write

import _config

RUN = "2026-08-06-orders-web"
NOTE = "qa-work/feature-notes/orders/rename.md"


@pytest.fixture
def cfg(project):
    root = project()
    write(root / RUNS / f"{RUN}.md", run_journal(env="dev", phases="[P1, P2]"))
    write(root / RUNS / f"{RUN}.events.jsonl", json.dumps({"ts": "2026-08-06T10:00:00Z", "sid": "s", "ev": "turn"}) + "\n")
    write(root / RUNS / "2026-08-05-orders-web.md", run_journal(status="in-progress"))
    write(root / NOTE, "# Note — так\n")
    write(root / "qa-work/context/rename.md", "context\n")
    write(root / "qa-work/test-cases/orders/smoke-v1.0.md", "cases\n")
    write(root / "qa-work/reports/orders/run.json", "{}")
    write(root / "qa-work/feature-notes/.hidden/secret.md", "hidden\n")
    write(root / "qa-work/feature-notes/orders/login.env", "PASSWORD=x\n")
    write(root / "secret.md", "outside\n")
    return _config.load(start=root)


def test_runs_newest_first(cfg):
    status, value = respond(cfg, "/api/runs")

    assert status == 200
    assert [(run["id"], run["status"], run["has_events"]) for run in value["runs"]] == [
        (RUN, "closed", True), ("2026-08-05-orders-web", "in-progress", False)]
    assert (value["runs"][0]["modules"], value["runs"][0]["phases"], value["runs"][0]["env"]) == (
        ["orders"], ["P1", "P2"], "dev")


def test_one_run_and_its_events(cfg):
    assert "status: closed" in respond(cfg, f"/api/runs/{RUN}")[1]["run"]["journal"]
    assert [row["state"] for row in respond(cfg, f"/api/runs/{RUN}")[1]["run"]["timeline"]["phases"]][:3] == [
        "done", "done", "skipped"]
    assert [row["ev"] for row in respond(cfg, f"/api/runs/{RUN}/events")[1]["events"]] == ["turn"]
    assert respond(cfg, "/api/runs/2026-08-05-orders-web/events") == (200, {"events": []})


def test_the_ticket_drafts_are_served_beside_the_notes(cfg):
    (cfg.root / "qa-work/writes").mkdir(parents=True)
    (cfg.root / "qa-work/writes/KEY-4.drafts.md").write_text("# Drafts", encoding="utf-8")

    listed = {row["path"]: row["kind"] for row in _runs.list_documents(cfg)}

    assert listed["qa-work/writes/KEY-4.drafts.md"] == "writes"


def test_the_test_plan_is_a_document_of_its_own(cfg):
    (cfg.root / "qa-work/test-plans/orders").mkdir(parents=True)
    (cfg.root / "qa-work/test-plans/orders/rename.md").write_text("# Test plan", encoding="utf-8")

    listed = {row["path"]: row["kind"] for row in _runs.list_documents(cfg)}

    assert listed["qa-work/test-plans/orders/rename.md"] == "plan"


def test_each_document_says_which_feature_it_is_about(cfg):
    write(cfg.root / "qa-work/context/KEY-4.security.md", "x\n")
    write(cfg.root / "qa-work/test-cases/orders/regression-v1.0.md",
          "## Links\n\n- Feature note: `qa-work/feature-notes/orders/KEY-4.md`\n")
    write(cfg.root / "qa-work/reports/shop/orders/KEY-4/2026-08-06-orders-web.md", "x\n")

    features = {row["path"]: row["features"] for row in _runs.list_documents(cfg)}

    assert features["qa-work/context/KEY-4.security.md"] == ["KEY-4"]
    assert features["qa-work/test-cases/orders/regression-v1.0.md"] == ["KEY-4"]
    assert features["qa-work/reports/shop/orders/KEY-4/2026-08-06-orders-web.md"] == ["KEY-4"]
    assert features["qa-work/test-cases/orders/smoke-v1.0.md"] == []
    assert features[NOTE] == ["rename"]


def test_documents_by_kind(cfg):
    listed = {row["path"]: row["kind"] for row in respond(cfg, "/api/documents")[1]["documents"]}

    assert listed == {NOTE: "note", "qa-work/context/rename.md": "context",
                      "qa-work/test-cases/orders/smoke-v1.0.md": "test_cases", "qa-work/reports/orders/run.json": "report"}
    assert respond(cfg, f"/api/documents/content?path={NOTE}")[1]["document"]["content"] == "# Note — так\n"


@pytest.mark.parametrize("target", [
    "/api/runs/unknown", "/api/runs/unknown/events", "/api/runs/..%2F..%2Fsecret", "/api/documents/content",
    "/api/documents/content?path=secret.md", "/api/documents/content?path=qa-work/feature-notes/../../secret.md",
    "/api/documents/content?path=/etc/hosts", "/api/documents/content?path=qa-work/feature-notes/.hidden/secret.md",
    "/api/documents/content?path=qa-work/feature-notes/orders/login.env", "/api/other", "/",
])
def test_nothing_else_is_served(cfg, target):
    assert respond(cfg, target) == (404, {"error": "not found"})


def test_a_link_out_of_the_folder_is_not_served(cfg):
    (cfg.root / "qa-work/feature-notes/link.md").symlink_to(cfg.root / "secret.md")

    assert "qa-work/feature-notes/link.md" not in [row["path"] for row in _runs.list_documents(cfg)]
    assert respond(cfg, "/api/documents/content?path=qa-work/feature-notes/link.md")[0] == 404


def test_a_large_file_is_refused(cfg):
    write(cfg.root / NOTE, "x" * (_runs.MAX_BYTES + 1))

    assert respond(cfg, f"/api/documents/content?path={NOTE}")[0] == 413


def test_a_document_is_listed_with_the_ids_the_list_of_features_counts(tmp_path):
    note, cases = tmp_path / "KEY-1.md", tmp_path / "cases.md"
    note.write_text("- [ ] BUG-1: a\n- [x] **BUG-2**: b\n> **BUG-1 · a**\n## BUG-3 · c\nsee BUG-9\n", encoding="utf-8")
    cases.write_text("### TC-1.1 one\n#### TC-1.2a two\n### TC-1.1 again\nTC-9.9\n", encoding="utf-8")

    assert _runs._counted("note", note) == {"bugs": ["BUG-1", "BUG-2", "BUG-3"]}
    assert _runs._counted("test_cases", cases) == {"cases": ["TC-1.1", "TC-1.2a"]}
    assert _runs._counted("context", note) == {}

"""OTLP export: a receiving endpoint, and projects whose run has a recorded event file to export."""
from __future__ import annotations

import pytest
from factories.qa_files import RUNS
from helpers import DATA, write
from support.http_server import OtlpReceiver

PRICING = ('[pricing]\nas_of = "2026-12-01"\n'
           '[pricing.models.opus]\ninput = 5\noutput = 25\ncache_write = 6.25\ncache_read = 0.5\n')


@pytest.fixture
def otlp_receiver():
    receiver = OtlpReceiver()
    yield receiver
    receiver.stop()


@pytest.fixture
def export_project(project, otlp_receiver):
    """Factory: a project whose run (orders-web) has the event file tests/data/observability/run.events.jsonl
    (P1 passed in session s1; s2 is in P2 with a guard block and a running sub-agent). Returns (root, journal).
    `endpoint` defaults to the receiver; opus prices are set."""
    def build(enabled: str = "yes", endpoint: str | None = None, timeout_s: int = 2, name: str = "2026-12-11-orders-web",
              pricing: bool = True):
        root = project(f'\n[observability]\nenabled = "{enabled}"\nendpoint = "{endpoint or otlp_receiver.url}"\n'
                       f'headers_env = "QR_OTLP_HEADERS"\ntimeout_s = {timeout_s}\n' + (PRICING if pricing else ""))
        journal = write(root / RUNS / f"{name}.md", "# run\n")
        write(root / RUNS / f"{name}.events.jsonl", (DATA / "observability" / "run.events.jsonl").read_text())
        return root, journal
    return build

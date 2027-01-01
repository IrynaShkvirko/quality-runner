"""A local HTTP server that records POSTs: one per test session, emptied before each test."""
from __future__ import annotations

import pytest
from support.http_server import RecordingServer


@pytest.fixture(scope="session")
def _http_server():
    server = RecordingServer()
    yield server
    server.stop()


@pytest.fixture
def http_server(_http_server):
    _http_server.requests.clear()
    return _http_server


@pytest.fixture
def exporter(http_server, config_for, monkeypatch):
    """An OTLP/HTTP exporter pointed at the recording server, with the header `X-Token: abc` from QR_T_HDR."""
    import _otel
    monkeypatch.setenv("QR_T_HDR", "X-Token=abc")
    cfg = config_for(f'\n[observability]\nendpoint = "{http_server.base}/"\nheaders_env = "QR_T_HDR"\n')
    return _otel.OtlpHttpExporter(cfg)

"""ui_server: requests without the token, from another host name or from another origin are refused."""
import http.client
import subprocess
import sys
import threading

import pytest
from helpers import REPO
from ui_server import UiServer, main

TOKEN = "test-token"


@pytest.fixture
def server():
    instance = UiServer(port=0, token=TOKEN)
    thread = threading.Thread(target=instance.serve_forever, daemon=True)
    thread.start()
    yield instance
    instance.shutdown()
    instance.server_close()


def request(server, method="GET", path="/api/health", token=TOKEN, **headers):
    connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=10)
    if token is not None:
        headers.setdefault("Authorization", f"Bearer {token}")
    connection.request(method, path, headers=headers)
    response = connection.getresponse()
    status, body = response.status, response.read()
    connection.close()
    return status, body


def test_listens_on_loopback_only(server):
    assert server.server_address[0] == "127.0.0.1"


def test_with_the_token(server):
    assert request(server) == (200, b'{"ok": true}')
    assert request(server, Host=f"localhost:{server.server_port}")[0] == 200


@pytest.mark.parametrize("method", ["GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"])
def test_without_the_token_every_method_is_refused(server, method):
    assert request(server, method, token=None)[0] == 401


@pytest.mark.parametrize("value", ["", "Bearer", "Bearer wrong", TOKEN, f"Basic {TOKEN}", "Bearer caf\xe9"])
def test_wrong_credentials(server, value):
    assert request(server, token=None, Authorization=value)[0] == 401


def test_another_host_name_is_refused(server):
    assert request(server, Host=f"attacker.example:{server.server_port}")[0] == 403


def test_a_change_from_another_origin_is_refused(server):
    assert request(server, "POST", Origin="http://127.0.0.1:3000")[0] == 403
    assert request(server, "POST", Origin=f"http://127.0.0.1:{server.server_port}")[0] == 404


@pytest.fixture
def web(tmp_path):
    root = tmp_path / "dist"
    (root / "assets").mkdir(parents=True)
    (root / "index.html").write_text("<title>app</title>")
    (root / "assets" / "app.js").write_text("run()")
    (root / "notes.txt").write_text("not a web file")
    (tmp_path / "secret.js").write_text("outside the build")
    instance = UiServer(port=0, token=TOKEN, web_root=root)
    thread = threading.Thread(target=instance.serve_forever, daemon=True)
    thread.start()
    yield instance
    instance.shutdown()
    instance.server_close()


def test_the_app_is_served_without_the_token(web):
    assert request(web, path="/", token=None) == (200, b"<title>app</title>")
    assert request(web, path="/assets/app.js?v=1", token=None) == (200, b"run()")


@pytest.mark.parametrize("path", ["/../secret.js", "/%2e%2e/secret.js", "//etc/passwd", "/notes.txt", "/assets", "/x"])
def test_only_files_of_the_build_are_served(web, path):
    assert request(web, path=path, token=None)[0] == 404


def test_the_app_is_not_served_under_another_host_name(web):
    assert request(web, path="/", token=None, Host=f"attacker.example:{web.server_port}")[0] == 403


def test_the_api_still_needs_the_token(web):
    assert request(web, path="/api/runs", token=None)[0] == 401
    assert request(web, path="/api", token=None)[0] == 401


def test_the_page_may_load_only_its_own_files(web):
    connection = http.client.HTTPConnection("127.0.0.1", web.server_port, timeout=10)
    connection.request("GET", "/")
    policy = connection.getresponse().headers["Content-Security-Policy"]
    connection.close()

    assert policy.startswith("default-src 'self';")


def test_each_start_makes_a_new_token():
    with UiServer(port=0) as first, UiServer(port=0) as second:
        assert first.token != second.token and len(first.token) >= 32


def test_a_taken_port_is_an_error(server, project):
    with pytest.raises(SystemExit):
        main(["--port", str(server.server_port), "--project", str(project())])


def test_a_folder_without_a_config_is_an_error(bare_dir, monkeypatch, capsys):
    monkeypatch.delenv("QUALITY_RUNNER_CONFIG", raising=False)

    with pytest.raises(SystemExit):
        main(["--port", "0", "--project", str(bare_dir)])

    assert "quality-runner.toml not found" in capsys.readouterr().err


def test_runs_as_a_script():
    completed = subprocess.run([sys.executable, str(REPO / "ui" / "ui_server.py"), "--help"],
                               capture_output=True, text=True, timeout=60, cwd=str(REPO.parent))

    assert completed.returncode == 0, completed.stderr

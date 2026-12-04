"""scripts/list_models.py: 가짜 서버로 GET /models 호출, 오류 표시, 키·주소를 찍지 않는지 본다."""

from __future__ import annotations

import importlib.util
import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from types import ModuleType

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "list_models.py"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("list_models", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


lm = _load()
SECRET_KEY = "secret-key-123"


@pytest.fixture
def server():
    seen: list[tuple[str, str | None]] = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            seen.append((self.path, self.headers.get("Authorization")))
            if self.headers.get("Authorization") == "Bearer bad":
                self.send_response(401)
                self.end_headers()
                return
            body = json.dumps({"data": [{"id": "secret-b"}, {"id": "secret-a"}]}).encode()
            self.send_response(200)
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    httpd = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_port}/secret/v1", seen
    httpd.shutdown()


def _run(monkeypatch, capsys, base_url: str, key: str) -> tuple[int, str]:
    monkeypatch.setattr("builtins.input", lambda _prompt: base_url)
    monkeypatch.setattr(lm, "getpass", lambda _prompt: key)
    monkeypatch.setattr(lm.os, "system", lambda _cmd: 0)
    code = lm.main()
    return code, capsys.readouterr().out


def test_models_url_strips_chat_completions():
    assert lm.models_url("https://h/v1/chat/completions/") == "https://h/v1/models"
    assert lm.models_url("https://h/v1/") == "https://h/v1/models"


def test_lists_sorted_ids_with_bearer(server, monkeypatch, capsys):
    base, seen = server
    code, out = _run(monkeypatch, capsys, base + "/chat/completions", SECRET_KEY)
    assert code == 0
    assert seen == [("/secret/v1/models", f"Bearer {SECRET_KEY}")]
    assert out.splitlines() == ["모델 2개", "secret-a", "secret-b"]


def test_no_key_sends_no_auth(server, monkeypatch, capsys):
    base, seen = server
    assert _run(monkeypatch, capsys, base, "")[0] == 0
    assert seen[0][1] is None


def test_http_error_shows_code_only(server, monkeypatch, capsys):
    base, _ = server
    code, out = _run(monkeypatch, capsys, base, "bad")
    assert code == 1
    assert "401" in out and "secret" not in out and "127.0.0.1" not in out


def test_connection_error_hides_address(monkeypatch, capsys):
    code, out = _run(monkeypatch, capsys, "http://127.0.0.1:1/secret", SECRET_KEY)
    assert code == 1
    assert "연결 실패" in out and "secret" not in out


def test_layout_fits_screen():
    ids = [f"model-{i:03d}" for i in range(100)]
    lines = lm.layout(ids)
    assert len(lines) <= lm.SCREEN_LINES and all(len(line) <= lm.WIDTH for line in lines)
    assert sorted(" ".join(lines).split()) == ids

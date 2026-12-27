"""Test adapter Gemini bằng một HTTP server giả lập cục bộ (không cần API key thật)."""
from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from app import llm


class _Handler(BaseHTTPRequestHandler):
    def do_POST(self):  # noqa: N802
        length = int(self.headers.get("content-length", 0))
        body = json.loads(self.rfile.read(length) or b"{}")
        self.server.received = {
            "path": self.path,
            "api_key": self.headers.get("x-goog-api-key"),
            "body": body,
        }
        payload = json.dumps(
            {"candidates": [{"content": {"parts": [{"text": "Giải thích thử nghiệm từ Gemini."}]}}]}
        ).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, *args):  # noqa: D102
        pass


@pytest.fixture()
def gemini_server():
    server = HTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield server
    server.shutdown()
    server.server_close()


def test_gemini_adapter_request_and_parse(monkeypatch, gemini_server):
    port = gemini_server.server_address[1]
    monkeypatch.setattr(llm, "GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(llm, "GEMINI_BASE_URL", f"http://127.0.0.1:{port}")
    monkeypatch.setattr(llm, "GEMINI_MODEL", "gemini-test")

    text = llm._generate_gemini("Dữ liệu: {}")
    assert text == "Giải thích thử nghiệm từ Gemini."

    received = gemini_server.received
    assert received["path"] == "/v1beta/models/gemini-test:generateContent"
    assert received["api_key"] == "test-key"
    body = received["body"]
    assert "system_instruction" in body
    assert body["contents"][0]["parts"][0]["text"] == "Dữ liệu: {}"


def test_generate_dispatch_gemini(monkeypatch):
    monkeypatch.setattr(llm, "LLM_ENABLED", True)
    monkeypatch.setattr(llm, "LLM_PROVIDER", "gemini")
    monkeypatch.setattr(llm, "_generate_gemini", lambda prompt: "ok")

    text, source = llm.generate(score=0.5, band="medium", cutoff=8, risk_drivers=[], protect_drivers=[])
    assert (text, source) == ("ok", "llm")

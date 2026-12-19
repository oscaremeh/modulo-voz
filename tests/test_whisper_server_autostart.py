"""whisper-local starts whisper.cpp's server when nothing answers (fake programs, loopback only)."""

from __future__ import annotations

import asyncio
import os
import socket
import sys
from pathlib import Path

import pytest

from piloto.audio import whisper_server
from piloto.audio.local_speech import LocalSpeechError
from piloto.audio.stt import LocalWhisper
from piloto.config import Config

FAKE_SERVER = r'''#!{python}
import json, sys
from http.server import BaseHTTPRequestHandler, HTTPServer
args = sys.argv[1:]
open({log!r}, "w").write(json.dumps(args))
host = args[args.index("--host") + 1]; port = int(args[args.index("--port") + 1])
path = args[args.index("--inference-path") + 1]
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0); self.rfile.read(n)
        body = json.dumps({{"text": "hola mundo" if self.path == path else "wrong path"}}).encode()
        self.send_response(200); self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
srv = HTTPServer((host, port), H)
srv.timeout = 0.5
import time
end = time.time() + 20
while time.time() < end:
    srv.handle_request()
'''


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture
def fake_install(tmp_path, monkeypatch):
    os.chmod(tmp_path, 0o755)
    bindir = tmp_path / "bin"
    bindir.mkdir(mode=0o755)
    log = tmp_path / "argv.json"
    exe = bindir / "whisper-server"
    exe.write_text(FAKE_SERVER.format(python=sys.executable, log=str(log)))
    exe.chmod(0o755)
    model = tmp_path / "ggml-small.bin"
    with open(model, "wb") as f:
        f.truncate(whisper_server.MIN_MODEL_BYTES)
    monkeypatch.setenv("PILOTO_WHISPER_SERVER_BIN", str(exe))
    monkeypatch.setenv("PILOTO_WHISPER_MODEL", str(model))
    monkeypatch.setenv("PILOTO_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("PILOTO_WHISPER_AUTOSTART", "1")
    yield exe, model, log
    whisper_server.stop_started()


def test_first_utterance_starts_the_server_and_is_transcribed(fake_install):
    exe, model, log = fake_install
    port = free_port()
    stt = LocalWhisper("", f"http://127.0.0.1:{port}/v1", language="es")
    text = asyncio.run(stt.transcribe(b"\x00\x00" * 1600, 16000))
    assert text == "hola mundo"
    import json

    argv = json.loads(log.read_text())
    assert argv[argv.index("--host") + 1] == "127.0.0.1"
    assert argv[argv.index("--port") + 1] == str(port)
    assert argv[argv.index("--inference-path") + 1] == "/v1/audio/transcriptions"
    assert argv[argv.index("-l") + 1] == "es"
    assert argv[argv.index("-m") + 1] == str(model)
    assert (Path(os.environ["PILOTO_DATA_DIR"]) / "whisper-server.log").exists()


def test_missing_program_says_in_spanish_how_to_install(tmp_path, monkeypatch):
    monkeypatch.setenv("PILOTO_WHISPER_SERVER_BIN", str(tmp_path / "nope" / "whisper-server"))
    monkeypatch.setenv("PILOTO_DATA_DIR", str(tmp_path / "data"))
    with pytest.raises(LocalSpeechError) as e:
        whisper_server.ensure_running(f"http://127.0.0.1:{free_port()}/v1", "es")
    assert str(e.value) == whisper_server.INSTALL_SHORT and len(str(e.value)) <= 40
    assert "brew install whisper-cpp" in e.value.detail and "ggml-small.bin" in e.value.detail


def test_missing_model_says_in_spanish_where_to_get_it(fake_install, tmp_path, monkeypatch):
    monkeypatch.setenv("PILOTO_WHISPER_MODEL", str(tmp_path / "missing.bin"))
    with pytest.raises(LocalSpeechError) as e:
        whisper_server.ensure_running(f"http://127.0.0.1:{free_port()}/v1", "es")
    assert str(e.value) == whisper_server.MODEL_SHORT and len(str(e.value)) <= 40
    assert "modelo" in e.value.detail and "PILOTO_WHISPER_MODEL" in e.value.detail


def test_a_server_already_running_is_left_alone(monkeypatch):
    calls = []
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        s.listen()
        port = s.getsockname()[1]
        assert whisper_server.ensure_running(f"http://127.0.0.1:{port}/v1", popen=calls.append) == "running"
    assert calls == []


def test_models_prefer_small_then_base_and_skip_test_and_english_models(tmp_path, monkeypatch):
    monkeypatch.setattr(whisper_server, "REPO_MODELS", tmp_path / "repo" / "modelos")
    home = tmp_path
    share = home / ".cache/whisper"
    share.mkdir(parents=True)
    (share / "for-tests-ggml-tiny.bin").write_bytes(b"x")
    big = whisper_server.MIN_MODEL_BYTES
    for name in ("ggml-base.bin", "ggml-small.en.bin"):
        with open(share / name, "wb") as f:
            f.truncate(big)
    env = {"PILOTO_DATA_DIR": str(home / "data")}
    assert whisper_server.find_model(env, home) == str(share / "ggml-base.bin")
    with open(share / "ggml-small.bin", "wb") as f:
        f.truncate(big)
    assert whisper_server.find_model(env, home) == str(share / "ggml-small.bin")
    (share / "ggml-tiny.bin").write_bytes(b"tiny")
    assert whisper_server.find_model({"PILOTO_WHISPER_MODEL": str(home / "none.bin")}, home) is None


def test_autostart_can_be_turned_off():
    assert whisper_server.autostart_enabled({}) is True
    assert whisper_server.autostart_enabled({"PILOTO_WHISPER_AUTOSTART": "0"}) is False


def test_defaults_are_local_spanish_speech():
    cfg = Config()
    assert cfg.stt == "whisper-local" and cfg.stt_language == "es"


def test_the_repo_models_folder_comes_first(tmp_path, monkeypatch):
    repo = tmp_path / "modelos"
    repo.mkdir()
    with open(repo / "ggml-small.bin", "wb") as f:
        f.truncate(whisper_server.MIN_MODEL_BYTES)
    monkeypatch.setattr(whisper_server, "REPO_MODELS", repo)
    assert whisper_server.find_model({}, tmp_path / "home") == str(repo / "ggml-small.bin")

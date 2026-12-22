"""Startup removes control files nobody uses, and never one in use.
Always in a temporary folder, never ~/.piloto."""

import asyncio
import json
import os
import socket
import sys
import time
from pathlib import Path

import pytest

from piloto import server
from piloto.config import Config
from ws_test_server import socket_dir

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="unix sockets")


@pytest.fixture
def folder():
    with socket_dir() as tmp:
        yield Path(tmp)


def closed_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def age(path, seconds=3600):
    t = time.time() - seconds
    os.utime(path, (t, t))


def left_behind(folder, port=None) -> Path:
    path = folder / f"control-{port or closed_port()}.sock"
    with socket.socket(socket.AF_UNIX) as s:
        s.bind(str(path))
    age(path)
    return path


def test_only_dead_controls_go(folder):
    dead = left_behind(folder)
    dead_json = folder / f"control-{closed_port()}.json"
    dead_json.write_text(json.dumps({"port": closed_port(), "token": "x"}))
    age(dead_json)
    alive = folder / f"control-{closed_port()}.sock"
    with socket.socket(socket.AF_UNIX) as s:
        s.bind(str(alive))
        s.listen()
        age(alive)
        removed = server.clean_stale_controls(folder, folder / "control-1.sock")
        assert alive.exists()
    assert sorted(removed) == sorted([dead.name, dead_json.name])
    assert not dead.exists() and not dead_json.exists()


def test_a_brain_that_answers_on_its_port_keeps_its_files(folder):
    with socket.create_server(("127.0.0.1", 0)) as brain:
        port = brain.getsockname()[1]
        kept = [left_behind(folder, port), folder / f"control-{closed_port()}.json"]
        kept[1].write_text(json.dumps({"port": port, "token": "x"}))
        age(kept[1])
        assert server.clean_stale_controls(folder, folder / "x") == []
    assert all(p.exists() for p in kept)


def test_own_recent_and_unrelated_files_stay(folder):
    own, recent = left_behind(folder), left_behind(folder)
    os.utime(recent)  # a brain that is starting now
    others = [folder / n for n in ("tasks.sqlite", "acting.lock", "control-9.json", "control-8.sock", "control-x.sock")]
    for path in others:
        path.write_text("not json")
        age(path)
    link = folder / f"control-{closed_port()}.sock"
    link.symlink_to(others[0])
    assert server.clean_stale_controls(folder, own) == []
    assert all(p.exists() for p in [own, recent, *others, link])


def test_any_doubt_keeps_the_file(folder, monkeypatch):
    path = left_behind(folder)

    class Slow(socket.socket):
        def connect(self, address):
            raise TimeoutError

    monkeypatch.setattr(server.socket, "socket", Slow)
    assert server.clean_stale_controls(folder, folder / "x") == [] and path.exists()


def test_a_missing_folder_is_not_an_error(folder):
    assert server.clean_stale_controls(folder / "nope", folder / "x") == []


def test_starting_the_brain_cleans_its_folder_and_keeps_its_own_socket(folder, monkeypatch):
    dead, own = left_behind(folder), folder / "control-8765.sock"
    monkeypatch.setattr(server, "socket_path", lambda port: own)
    monkeypatch.setattr(server, "take_owner_token", lambda: None)

    async def run():
        brain = asyncio.create_task(server.serve("127.0.0.1", 0, Config(provider="fake", decider="fake")))
        async with asyncio.timeout(5):
            while dead.exists() or not own.exists():
                await asyncio.sleep(0.01)
        _, writer = await asyncio.open_unix_connection(str(own))
        writer.close()
        brain.cancel()
        with pytest.raises(asyncio.CancelledError):
            await brain

    asyncio.run(run())

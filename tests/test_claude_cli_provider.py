"""The claude-cli provider, driven by a fake `claude` executable (no network)."""

from __future__ import annotations

import asyncio
import json
import os
import sys
from pathlib import Path

import pytest

from piloto.config import Config
from piloto.providers import ProviderError, get_provider
from piloto.providers import claude_cli
from piloto.types import Frame, Message

FAKE = r'''#!{python}
import json, os, sys
log = {log!r}
line = sys.stdin.readline()
with open(log, "w") as f:
    json.dump({{"argv": sys.argv[1:], "env": dict(os.environ), "stdin": json.loads(line), "cwd": os.getcwd()}}, f)
mode = {mode!r}
def out(ev):
    sys.stdout.write(json.dumps(ev) + "\n"); sys.stdout.flush()
out({{"type": "system", "subtype": "init"}})
if mode == "stream":
    out({{"type": "stream_event", "event": {{"type": "message_start", "message": {{"usage": {{"input_tokens": 12}}}}}}}})
    for part in ["say hola\n", "click 10 20\n"]:
        out({{"type": "stream_event", "event": {{"type": "content_block_delta", "delta": {{"type": "text_delta", "text": part}}}}}})
    out({{"type": "stream_event", "event": {{"type": "message_delta", "delta": {{"stop_reason": "end_turn"}}, "usage": {{"output_tokens": 7}}}}}})
    out({{"type": "result", "subtype": "success", "is_error": False, "result": "say hola\nclick 10 20\n"}})
elif mode == "result":
    out({{"type": "result", "subtype": "success", "is_error": False, "result": "done listo"}})
elif mode == "error":
    out({{"type": "result", "subtype": "success", "is_error": True, "result": "Invalid API key. Please run /login"}})
elif mode == "crash":
    sys.stderr.write("boom\n"); sys.exit(3)
'''


def make_fake(tmp_path: Path, mode: str) -> tuple[str, Path]:
    bindir = tmp_path / "bin"
    bindir.mkdir(mode=0o755, exist_ok=True)
    os.chmod(tmp_path, 0o755)
    log = tmp_path / "call.json"
    exe = bindir / "claude"
    exe.write_text(FAKE.format(python=sys.executable, log=str(log), mode=mode))
    exe.chmod(0o755)
    return str(exe), log


def frame() -> Frame:
    return Frame(jpeg=b"\xff\xd8fakejpeg", width=100, height=50, t=0.0)


async def collect(p, messages, images=()):
    return [d async for d in p.stream(messages, images=images)]


def test_streams_text_deltas_and_sends_one_user_line(tmp_path, monkeypatch):
    exe, log = make_fake(tmp_path, "stream")
    env = {"HOME": str(tmp_path), "PATH": "/usr/bin", "ANTHROPIC_API_KEY": "sk-ant-secret", "CLAUDE_API_KEY": "x"}
    p = claude_cli.ClaudeCLIProvider("", claude_bin=exe, workdir=str(tmp_path / "work"), env=env)
    msgs = [Message("system", "Eres Piloto."), Message("user", "abre Safari")]
    out = asyncio.run(collect(p, msgs, [frame()]))
    assert "".join(out) == "say hola\nclick 10 20\n"
    assert p.timing.input_tokens == 12 and p.timing.output_tokens == 7
    call = json.loads(log.read_text())
    argv = call["argv"]
    assert argv[:1] == ["-p"]
    assert argv[argv.index("--input-format") + 1] == "stream-json"
    assert argv[argv.index("--output-format") + 1] == "stream-json"
    assert "--verbose" in argv
    assert argv[argv.index("--model") + 1] == "haiku"
    assert argv[argv.index("--tools") + 1] == ""
    assert argv[argv.index("--system-prompt") + 1] == "Eres Piloto."
    # No API key reaches the CLI: it uses the signed-in Claude plan.
    assert "ANTHROPIC_API_KEY" not in call["env"] and "CLAUDE_API_KEY" not in call["env"]
    assert Path(call["cwd"]).resolve() == (tmp_path / "work").resolve()
    content = call["stdin"]["message"]["content"]
    assert call["stdin"]["type"] == "user"
    assert content[0]["type"] == "image" and content[0]["source"]["media_type"] == "image/jpeg"
    assert content[-1] == {"type": "text", "text": "abre Safari"}


def test_falls_back_to_result_text(tmp_path):
    exe, _ = make_fake(tmp_path, "result")
    p = claude_cli.ClaudeCLIProvider("sonnet", claude_bin=exe, env={"HOME": str(tmp_path)})
    assert asyncio.run(collect(p, [Message("user", "hola")])) == ["done listo"]
    assert p.name == "claude-cli:sonnet"


def test_error_result_raises_with_sign_in_hint(tmp_path):
    exe, _ = make_fake(tmp_path, "error")
    p = claude_cli.ClaudeCLIProvider("", claude_bin=exe, env={"HOME": str(tmp_path)})
    with pytest.raises(ProviderError) as e:
        asyncio.run(collect(p, [Message("user", "hola")]))
    assert "claude" in str(e.value).lower() and "iniciar sesión" in str(e.value)


def test_crash_without_result_raises(tmp_path):
    exe, _ = make_fake(tmp_path, "crash")
    p = claude_cli.ClaudeCLIProvider("", claude_bin=exe, env={"HOME": str(tmp_path)})
    with pytest.raises(ProviderError, match="boom"):
        asyncio.run(collect(p, [Message("user", "hola")]))


def test_missing_cli_says_how_to_install():
    p = claude_cli.ClaudeCLIProvider("", claude_bin=None)
    with pytest.raises(ProviderError, match="claude"):
        asyncio.run(collect(p, [Message("user", "hola")]))


def test_registry_accepts_bare_and_model_specs(monkeypatch, tmp_path):
    monkeypatch.setattr(claude_cli, "find_claude", lambda config=None: None)
    p = get_provider("claude-cli", Config(data_dir=str(tmp_path)))
    assert p.name == "claude-cli:haiku" and p.coordinate_space == "pixels"
    assert get_provider("claude-cli:haiku", Config(data_dir=str(tmp_path))).name == "claude-cli:haiku"
    assert get_provider("claude-cli:sonnet", Config(data_dir=str(tmp_path))).model == "sonnet"


def test_find_claude_uses_trusted_explicit_path(tmp_path):
    exe, _ = make_fake(tmp_path, "result")
    assert claude_cli.find_claude(env={"PILOTO_CLAUDE_BIN": exe}) == exe
    assert claude_cli.find_claude(env={"PILOTO_CLAUDE_BIN": "relative/claude"}) is None
    found = claude_cli.find_claude(env={"PATH": str(Path(exe).parent)}, home=tmp_path / "nohome")
    assert found == exe


def test_multi_turn_conversation_is_flattened():
    system, line = claude_cli.build_input(
        [Message("system", "S"), Message("user", "uno"), Message("assistant", "dos"), Message("user", "tres")], []
    )
    assert system == "S"
    text = line["message"]["content"][-1]["text"]
    assert "[user]\nuno" in text and "[assistant]\ndos" in text and text.endswith("tres")


def test_the_default_planner_is_anthropics_api_even_with_claude_installed(monkeypatch):
    """Claude Code is an option chosen by hand, never the default."""
    from piloto import config

    monkeypatch.setattr(claude_cli, "find_claude", lambda *a, **k: "/opt/homebrew/bin/claude")
    assert config.default_provider() == config.ANTHROPIC_SPEC == Config().provider


def test_find_claude_with_finders_short_path_looks_in_the_usual_folders(tmp_path):
    """Piloto.app opened from Finder has PATH=/usr/bin:/bin:/usr/sbin:/sbin:
    `claude` in ~/.local/bin or ~/.claude/local must still be found."""
    finder = {"PATH": "/usr/bin:/bin:/usr/sbin:/sbin"}
    for sub in (".local/bin", ".claude/local"):
        home = tmp_path / sub.replace("/", "-")
        folder = home / sub
        folder.mkdir(parents=True)
        for d in (home, *folder.relative_to(home).parents, folder.relative_to(home)):
            os.chmod(home / d, 0o755)
        exe = folder / "claude"
        exe.write_text("#!/bin/sh\nexit 0\n")
        exe.chmod(0o755)
        assert claude_cli.find_claude(env=finder, home=home) == str(exe), sub
        # The CLI's own trimmed PATH keeps the folder it lives in.
        assert str(folder) in claude_cli.child_env(str(exe), env=finder, home=home)["PATH"].split(os.pathsep)


def test_the_app_spec_claude_cli_reaches_the_brain_as_chosen(tmp_path, monkeypatch):
    """Piloto.app starts `serve --app-provider claude-cli:haiku` when no key is
    saved and `claude` is installed (ModelChoice.firstWorking)."""
    from piloto.cli import APP_PROVIDERS, KEY_ENV_FOR
    from piloto.config import load_config

    monkeypatch.delenv("PILOTO_PROVIDER", raising=False)
    path = tmp_path / "config.toml"
    path.write_text("")
    cfg = load_config(path, app_provider="claude-cli:haiku")
    assert cfg.provider == "claude-cli:haiku" and not cfg.provider_note
    assert APP_PROVIDERS["claude code"] == "claude-cli"
    assert KEY_ENV_FOR.get("claude-cli") is None, "needs no API key"


def test_the_app_offers_claude_code_but_never_picks_it():
    """Kept in step with the app: Claude Code is in the provider list, and
    the first pick without a key is still the Demo model."""
    from piloto import first_model

    root = Path(__file__).resolve().parents[1]
    launch = (root / "app/Sources/PilotoCore/BrainLaunch.swift").read_text()
    assert 'vendor: "claude-cli", keyAccount: nil,\n                 defaultModel: "haiku"' in launch
    no_key = lambda vendor: False  # noqa: E731
    assert first_model.pick(no_key, lambda: False, lambda: []) == "fake:demo"

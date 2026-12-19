"""Apps Piloto never opens or acts in (terminals, script editors, Keychain
Access, Privacy & Security): the gate denies, never asks."""

import asyncio

import pytest

from piloto.commands import parse_line
from piloto.decide.fake import FakeDecider
from piloto.safety import blocked_apps
from piloto.safety.gate import SafetyGate

from brain_host import as_brain_host


def gate(monkeypatch) -> SafetyGate:
    as_brain_host(monkeypatch, "macos")
    return SafetyGate(FakeDecider({"risk": 0}), platform="macos")


def assess(g: SafetyGate, line: str, **kw):
    cmd = parse_line(line, width=1000, height=800)
    assert cmd is not None and hasattr(cmd, "verb"), (line, cmd)
    return asyncio.run(g.assess(cmd, **kw))


BLOCKED_OPENS = [
    'open "Terminal"',
    'open "terminal"',
    'open "/Applications/Utilities/Terminal.app"',
    'open "com.apple.Terminal"',
    'open "iTerm"',
    'open "iTerm2"',
    'open "Warp"',
    'open "dev.warp.Warp-Stable"',
    'open "Ghostty"',
    'open "Script Editor"',
    'open "Editor de Scripts"',
    'open "Keychain Access"',
    'open "Acceso a Llaveros"',
    'open "Automator"',
    'open "Atajos"',
    'open "Utilidad de Discos"',
    'open "~/Desktop/instalar.command"',
    'open "~/Downloads/setup.sh"',
    'open "System Settings > Privacy & Security"',
    'open "Ajustes del Sistema › Privacidad y seguridad"',
    'open "Privacy & Security"',
]


@pytest.mark.parametrize("line", BLOCKED_OPENS)
def test_opening_a_blocked_app_is_denied(monkeypatch, line):
    v = assess(gate(monkeypatch), line)
    assert v.action == "deny", (line, v)
    assert "por seguridad" in v.reason


def test_settings_links_are_refused_before_the_gate():
    assert not hasattr(parse_line('open "x-apple.systempreferences:com.apple.preference.security?Privacy"'), "verb")
    assert blocked_apps.open_refusal("x-apple.systempreferences:com.apple.preference.security?Privacy_Accessibility")


@pytest.mark.parametrize(
    "line",
    [
        'open "Safari"',
        'open "Notes"',
        'open "Notas"',
        'open "Downloads"',
        'open "System Settings"',
        'open "https://example.com/terminal"',
        'open "https://example.com/setup.sh"',
    ],
)
def test_ordinary_opens_are_not_denied(monkeypatch, line):
    assert assess(gate(monkeypatch), line).action != "deny"


@pytest.mark.parametrize(
    "front", ["com.apple.Terminal", "Terminal", "com.googlecode.iterm2", "com.apple.ScriptEditor2", "com.apple.keychainaccess"]
)
@pytest.mark.parametrize("line", ['type "ls"', "press enter", "click 10 10", 'press cmd+v'])
def test_input_with_a_blocked_app_in_front_is_denied(monkeypatch, front, line):
    g = gate(monkeypatch)
    g.set_front(front)
    v = assess(g, line)
    assert v.action == "deny", (front, line, v)


def test_the_app_argument_counts_too(monkeypatch):
    assert assess(gate(monkeypatch), 'type "ls"', app="com.apple.Terminal").action == "deny"


def test_input_in_ordinary_apps_is_not_denied(monkeypatch):
    g = gate(monkeypatch)
    g.set_front("com.apple.Safari", "Safari")
    assert assess(g, "click 10 10").action != "deny"
    assert assess(g, "scroll 10 10 0 100").action != "deny"


def test_privacy_panes_in_system_settings_are_denied(monkeypatch):
    g = gate(monkeypatch)
    g.set_front("com.apple.systempreferences", "System Settings")
    v = assess(g, "click 10 10", under='button "Privacy & Security"')
    assert v.action == "deny" and v.reason == blocked_apps.PRIVACY_REASON
    v = assess(g, "click 10 10", under='button "Privacidad y seguridad"')
    assert v.action == "deny"
    # Other panes are not refused outright.
    assert assess(g, "click 10 10", under='button "Wallpaper"').action != "deny"


def test_after_an_open_only_the_lines_own_app_counts(monkeypatch):
    g = gate(monkeypatch)
    g.set_front("com.apple.Terminal")
    assert assess(g, 'open "Safari"').action != "deny"
    assert assess(g, "click 10 10").action != "deny"
    assert assess(g, "click 10 10", app="com.apple.Terminal").action == "deny"
    # A new turn starts from what is in front again.
    g.set_front("com.apple.Terminal")
    assert assess(g, "click 10 10").action == "deny"


def test_reading_lines_are_not_blocked(monkeypatch):
    g = gate(monkeypatch)
    g.set_front("com.apple.Terminal")
    assert assess(g, 'say "hola"').action != "deny"

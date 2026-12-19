"""Doors around the blocklist (Lupa, 18-dic, findings 1 and 2): Spotlight
opens an app from its typed name, and macOS opens an app from its name in
any language. Both are denied like `open "Terminal"`."""

import asyncio

import pytest

from piloto.commands import parse_line
from piloto.decide.fake import FakeDecider
from piloto.safety import blocked_apps
from piloto.safety.gate import SafetyGate

from brain_host import as_brain_host

SPOT = {"role": "AXSearchField", "title": "Spotlight Search", "id": 1}
FINDER = {"role": "AXOutline", "title": "Documentos", "id": 4}
NOTE = {"role": "AXTextArea", "title": "Nota", "id": 2}


def gate(monkeypatch) -> SafetyGate:
    as_brain_host(monkeypatch, "macos")
    g = SafetyGate(FakeDecider({"risk": 0}), platform="macos")
    g.set_front("com.apple.finder", "Finder")
    return g


def run(g: SafetyGate, lines, targets):
    out = []
    for line in lines:
        cmd = parse_line(line, width=1000, height=800)
        assert cmd is not None and hasattr(cmd, "verb"), line
        out.append(g.ordered_verdict(cmd, asyncio.run(g.assess(cmd, targets=targets))).action)
    return out


OTHER_LANGUAGES = [
    "终端",
    "ターミナル",
    "Терминал",
    "Pääte",
    "Skripteditor",
    "Kurzbefehle",
    "Raccourcis",
    "Moniteur d'activité",
    "Moniteur d’activité",
    "Schlüsselbundverwaltung",
    "Festplattendienstprogramm",
    "Terminale",
]


@pytest.mark.parametrize("name", OTHER_LANGUAGES)
def test_open_by_a_name_in_another_language_is_denied(monkeypatch, name):
    assert run(gate(monkeypatch), [f'open "{name}"'], []) == ["deny"]


def test_invisible_marks_do_not_hide_a_name():
    assert blocked_apps.is_blocked_app("Festplatten\u00addienstprogramm")


@pytest.mark.parametrize(
    "typed",
    ["Terminal", "terminal", "ter", "Terminal.app", "com.apple.Terminal", "终端", "Kurzbefehle",
     "Editor de Scripts", "Atajos", "Llavero", "Warp", "shell"],
)
def test_spotlight_with_a_blocked_name_is_denied_and_return_too(monkeypatch, typed):
    got = run(gate(monkeypatch), ["press cmd+space", f'type "{typed}"', "press return"], [SPOT])
    assert got[1:] == ["deny", "deny"], got


def test_spotlight_path_from_lupas_report_is_denied(monkeypatch):
    # The exact path that ran allow, allow, allow with a known focus.
    g = gate(monkeypatch)
    assert run(g, ["press cmd+space"], [FINDER]) == ["allow"]
    assert run(g, ['type "Terminal"', "press return"], [SPOT]) == ["deny", "deny"]


def test_typing_in_the_spotlight_field_counts_without_cmd_space(monkeypatch):
    assert run(gate(monkeypatch), ['type "Terminal"'], [SPOT]) == ["deny"]


def test_spotlight_name_split_with_a_delete_is_still_denied(monkeypatch):
    got = run(gate(monkeypatch), ["press cmd+space", 'type "Terx"', "press delete", 'type "minal"'], [SPOT])
    assert got[-1] == "deny"


def test_raycast_or_alfred_shortcut_counts_too(monkeypatch):
    got = run(gate(monkeypatch), ["press option+space", 'type "Kurzbefehle"'], [FINDER])
    assert got[-1] == "deny"


@pytest.mark.parametrize("typed", ["Calculadora", "Safari", "Notas", "Recordatorios"])
def test_spotlight_still_opens_other_apps(monkeypatch, typed):
    got = run(gate(monkeypatch), ["press cmd+space", f'type "{typed}"', "press return"], [SPOT])
    assert got == ["allow", "allow", "allow"], got


def test_after_escape_the_word_terminal_types_anywhere(monkeypatch):
    g = gate(monkeypatch)
    run(g, ["press cmd+space", "press escape"], [SPOT])
    assert run(g, ['type "Terminal"'], [NOTE]) == ["allow"]


def test_typing_terminal_in_a_note_is_fine(monkeypatch):
    assert run(gate(monkeypatch), ['type "Abre la Terminal"'], [NOTE]) == ["allow"]

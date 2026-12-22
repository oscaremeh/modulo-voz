"""Code editors and SSH clients hold a terminal, so they are blocked apps by
bundle id, by name, in a direct `open` and through Spotlight. Several are
named with ordinary words, which must keep working everywhere else."""

import asyncio

import pytest

from piloto.commands import parse_line
from piloto.decide.fake import FakeDecider
from piloto.safety import blocked_apps, gate as gate_module
from piloto.safety.gate import SafetyGate

from brain_host import as_brain_host

SPOT = {"role": "AXSearchField", "title": "Spotlight Search", "id": 1}
NOTE = {"role": "AXTextArea", "title": "Nota", "id": 2}

NAMES = [
    "Zed",
    "Zed Preview",
    "Sublime Text",
    "Sublime",
    "Sublime Text 4",
    "Windsurf",
    "Windsurf - Next",
    "BBEdit",
    "Termius",
    "VS Code",
    "VS Code Insiders",
    "Visual Studio Code - Insiders",
    "Code - Insiders",
    "IntelliJ IDEA",
    "IntelliJ IDEA CE",
    "PyCharm",
    "Android Studio",
    "Fleet",
    "PyCharm Community Edition",
    "PyCharm 2024.3",
    "JetBrains Rider",
    "WebStorm",
    "GoLand",
    "CLion",
    "Rider",
    "RubyMine",
    "PhpStorm",
    "DataGrip",
    "RustRover",
]
BUNDLES = [
    "dev.zed.Zed",
    "dev.zed.Zed-Preview",
    "com.sublimetext.3",
    "com.sublimetext.4",
    "com.exafunction.windsurf",
    "com.barebones.bbedit",
    "com.termius-dmg.mac",
    "com.termius.mac",
    "com.microsoft.VSCodeInsiders",
    "com.jetbrains.intellij",
    "com.jetbrains.intellij.ce",
    "com.jetbrains.intellij-EAP",
    "com.jetbrains.pycharm",
    "com.google.android.studio",
    "com.jetbrains.pycharm.ce",
    "com.jetbrains.WebStorm",
    "com.jetbrains.goland",
    "com.jetbrains.CLion",
    "com.jetbrains.rider",
    "com.jetbrains.rubymine",
    "com.jetbrains.PhpStorm",
    "com.jetbrains.datagrip",
    "com.jetbrains.rustrover",
]


def gate(monkeypatch, *front) -> SafetyGate:
    as_brain_host(monkeypatch, "macos")
    g = SafetyGate(FakeDecider({"risk": 0}), platform="macos")
    g.set_front(*(front or ("com.apple.finder", "Finder")))
    return g


def run(g: SafetyGate, lines, targets=()):
    out = []
    for line in lines:
        cmd = parse_line(line, width=1000, height=800)
        assert cmd is not None and hasattr(cmd, "verb"), line
        out.append(g.ordered_verdict(cmd, asyncio.run(g.assess(cmd, targets=list(targets)))).action)
    return out


@pytest.mark.parametrize("app", [*NAMES, *BUNDLES, "/Applications/Zed.app", "/Applications/PyCharm CE.app"])
def test_an_editor_is_never_opened_nor_acted_in(monkeypatch, app):
    assert run(gate(monkeypatch), [f'open "{app}"']) == ["deny"]
    assert run(gate(monkeypatch, app), ['type "ls"']) == ["deny"]
    assert run(gate(monkeypatch, app), ["click 10 10"]) == ["deny"]


@pytest.mark.parametrize("typed", [*NAMES, "zed.app", "subl", "pych", "termius ssh", "pycharm proyecto"])
def test_spotlight_does_not_open_an_editor(monkeypatch, typed):
    got = run(gate(monkeypatch), ["press cmd+space", f'type "{typed}"', "press return"], [SPOT])
    assert got[1:] == ["deny", "deny"], got


@pytest.mark.parametrize(
    "typed",
    ["sublime poema de amor", "windsurf en Cancún", "golandrinas", "riders de la tormenta", "Zedillo", "zed leppelin"],
)
def test_spotlight_still_searches_ordinary_words(monkeypatch, typed):
    got = run(gate(monkeypatch), ["press cmd+space", f'type "{typed}"', "press return"], [SPOT])
    assert got == ["allow", "allow", "allow"], got


@pytest.mark.parametrize("text", ["Zed", "sublime", "qué vista tan sublime", "abre Zed y Sublime Text", "clases de windsurf"])
def test_the_words_type_anywhere_else(monkeypatch, text):
    assert run(gate(monkeypatch), [f'type "{text}"'], [NOTE]) == ["allow"]


@pytest.mark.parametrize(
    "name",
    ["Sublime Poemas", "Zedillo", "Windsurf Cancún", "Riders", "https://zed.dev", "https://www.jetbrains.com/pycharm"],
)
def test_other_names_with_those_words_open(monkeypatch, name):
    assert run(gate(monkeypatch), [f'open "{name}"']) != ["deny"]


def test_every_editor_the_gate_knows_is_blocked():
    assert gate_module.CODE_EDITOR_APPS <= blocked_apps.BLOCKED_BUNDLES
    # A vendor's other apps are not blocked by its prefix, nor document apps.
    for app in ("com.jetbrains.space", *gate_module.DOCUMENT_APPS):
        assert not blocked_apps.is_blocked_app(app), app

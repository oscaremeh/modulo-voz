"""`open "App"` in the terminal runner (act/openapp.py): no real app is opened."""

import asyncio
import plistlib
import subprocess

import pytest

from piloto.act.backend import DryRunBackend
from piloto.act.executor import Executor
from piloto.act.openapp import MacOpener, OpenError, find_app, installed_apps
from piloto.brain.prompt import system_prompt
from piloto.clock import SessionClock
from piloto.commands import parse_line
from piloto.safety import KillSwitch


def make_app(root, file, bundle, es=None, lproj=None):
    contents = root / f"{file}.app" / "Contents"
    (contents / "Resources").mkdir(parents=True)
    (contents / "Info.plist").write_bytes(plistlib.dumps({"CFBundleIdentifier": bundle, "CFBundleName": file}))
    if es:
        table = plistlib.dumps({"es": {"CFBundleDisplayName": es}})
        (contents / "Resources" / "InfoPlist.loctable").write_bytes(table)
    if lproj:
        (contents / "Resources" / "es.lproj").mkdir()
        strings = plistlib.dumps({"CFBundleDisplayName": lproj})
        (contents / "Resources" / "es.lproj" / "InfoPlist.strings").write_bytes(strings)


class Front:
    def __init__(self, *bundles):
        self.bundles = list(bundles)

    def front_pid(self):
        if len(self.bundles) > 1:
            self.bundles.pop(0)
        return 77

    def bundle_id(self, pid):
        return self.bundles[0]

    def app_name(self, pid):
        return "Calculadora"


@pytest.fixture
def apps(tmp_path):
    make_app(tmp_path, "Calculator", "com.apple.calculator", es="Calculadora")
    make_app(tmp_path, "Notes", "com.apple.Notes", lproj="Notas")
    make_app(tmp_path, "Google Chrome", "com.google.Chrome")
    make_app(tmp_path, "Terminal", "com.apple.Terminal")
    make_app(tmp_path, "Inocente", "com.apple.ScriptEditor2")
    make_app(tmp_path, "Uno Editor", "org.uno")
    make_app(tmp_path, "Dos Editor", "org.dos")
    return lambda: installed_apps([tmp_path])


def opener(apps, front, calls, code=0):
    def run(argv, **kw):
        calls.append(argv)
        return subprocess.CompletedProcess(argv, code, "", "")

    return MacOpener(front, apps, run, timeout_s=0.3, sleep=lambda s: None)


@pytest.mark.parametrize(
    "name, bundle",
    [
        ("Calculadora", "com.apple.calculator"),
        ("calculator.app", "com.apple.calculator"),
        ("notas", "com.apple.Notes"),
        ("Chrome", "com.google.Chrome"),
    ],
)
def test_finds_an_app_by_its_spanish_or_english_name(apps, name, bundle):
    assert find_app(name, apps()).bundle == bundle


@pytest.mark.parametrize("name", ["", "Nada", "Editor", "/Applications/Calculator.app", "https://example.com", "x:y"])
def test_refuses_what_is_not_one_installed_app(apps, name):
    calls = []
    with pytest.raises(OpenError):
        opener(apps, Front("com.apple.calculator"), calls).open(name)
    assert calls == []


@pytest.mark.parametrize("name", ["Terminal", "Inocente"])
def test_a_blocked_app_is_refused_by_its_real_bundle_id(apps, name):
    calls = []
    with pytest.raises(OpenError, match="seguridad"):
        opener(apps, Front("com.apple.calculator"), calls).open(name)
    assert calls == []


def test_opened_only_once_the_app_is_read_back_in_front(apps):
    calls = []
    got = opener(apps, Front("com.apple.Safari", "com.apple.Safari", "com.apple.calculator"), calls).open("Calculadora")
    assert (got.name, got.pid, len(calls)) == ("Calculadora", 77, 1)
    with pytest.raises(OpenError, match="did not come to the front"):
        opener(apps, Front("com.apple.Safari"), []).open("Calculadora")
    with pytest.raises(OpenError, match="could not be opened"):
        opener(apps, Front("com.apple.calculator"), [], code=1).open("Calculadora")


def test_a_stop_before_the_open_opens_nothing(apps):
    calls = []
    with pytest.raises(OpenError, match="kill switch"):
        opener(apps, Front("com.apple.calculator"), calls).open("Calculadora", lambda: True)
    assert calls == []


def test_the_executor_reports_the_app_or_the_failure(apps):
    def run(name):
        op = opener(apps, Front("com.apple.calculator"), [])
        executor = Executor(DryRunBackend(), SessionClock(), KillSwitch(), live=True, opener=op)
        return asyncio.run(executor.execute(parse_line(f'open "{name}"'), None))

    ok, bad = run("Calculadora"), run("Nada")
    assert (ok.error, ok.opened_app, ok.opened_pid, ok.injected) == (None, "Calculadora", 77, True)
    assert "no installed app" in bad.error and not bad.injected and bad.opened_pid is None


def test_the_prompt_offers_open_only_where_it_works():
    prompt = system_prompt(platform="macos", cli_open=True)
    assert 'open "Name"' in prompt and "cmd+space opens Spotlight" not in prompt and "mailto:" not in prompt
    for platform in ("windows", "linux"):
        assert system_prompt(platform=platform, cli_open=True) == system_prompt(platform=platform)
    assert system_prompt(platform="macos", cli_open=True, guide=True) == system_prompt(platform="macos", guide=True)

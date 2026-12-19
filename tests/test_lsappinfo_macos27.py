"""macOS 27 changed what `lsappinfo info -only ...` prints: `pid = 408`
instead of `"pid"=408`, `bundleID="..."` instead of `"CFBundleIdentifier"=...`,
and the name first on the line (`"Finder" ASN:...`). With the old patterns
front_pid() was None and every Return or typed text after a confirmation was
refused ("target app is not in front"). Both formats are read."""

import subprocess

import pytest

from piloto.act import focus
from piloto.act.focus import MacFrontApp

NEW_PID = (
    "[ NULL ]  [ NULL ]  \n    bundleID=[ NULL ] \n    bundle path=[ NULL ] \n"
    "    executable path=[ NULL ] \n    pid = 408 !cgsConnection !signalled type=[ NULL ]  "
    "flavor=[ NULL ]  Version=[ NULL ]  Arch=!!none \n"
)
NEW_BUNDLE = (
    '[ NULL ]  ASN:0x0-0x10010: (in front) \n    bundleID="com.apple.finder"\n'
    "    bundle path=[ NULL ] \n"
)
NEW_NAME = '"Finder" ASN:0x0-0x10010: (in front) \n    bundleID=[ NULL ] \n'


def fake_lsappinfo(monkeypatch, outputs: dict[str, str]):
    def run(args, **kw):
        key = "front" if args[1] == "front" else args[3]
        return subprocess.CompletedProcess(args, 0, stdout=outputs[key], stderr="")

    monkeypatch.setattr(focus.subprocess, "run", run)


def test_front_pid_reads_the_macos_27_format(monkeypatch):
    fake_lsappinfo(monkeypatch, {"front": "ASN:0x0-0x10010:\n", "pid": NEW_PID})
    assert MacFrontApp().front_pid() == 408


def test_bundle_id_and_name_read_the_macos_27_format(monkeypatch):
    fake_lsappinfo(monkeypatch, {"bundleid": NEW_BUNDLE, "name": NEW_NAME})
    assert MacFrontApp().bundle_id(408) == "com.apple.finder"
    assert MacFrontApp().app_name(408) == "Finder"


def test_the_old_format_still_reads(monkeypatch):
    fake_lsappinfo(
        monkeypatch,
        {"front": "ASN:0x0-0x1:\n", "pid": '"pid"=4242\n', "bundleid": '"CFBundleIdentifier"="com.apple.Safari"\n',
         "name": '"LSDisplayName"="Safari"\n'},
    )
    f = MacFrontApp()
    assert (f.front_pid(), f.bundle_id(4242), f.app_name(4242)) == (4242, "com.apple.Safari", "Safari")


def test_a_null_bundle_is_not_read_as_one(monkeypatch):
    fake_lsappinfo(monkeypatch, {"bundleid": "    bundleID=[ NULL ] \n"})
    assert MacFrontApp().bundle_id(1) is None


@pytest.mark.skipif(not __import__("sys").platform == "darwin", reason="Mac only")
def test_the_real_front_app_reads_on_this_mac():
    f = MacFrontApp()
    pid = f.front_pid()
    assert isinstance(pid, int) and pid > 0
    assert f.bundle_id(pid)

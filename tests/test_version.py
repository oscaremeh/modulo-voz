"""One version for a release: every copy matches pyproject.toml. A copy that
lags makes a release that reports the wrong version (piloto --version, the
Mac app)."""

from __future__ import annotations

import plistlib
import re
import tomllib
from pathlib import Path

import pytest

import piloto

ROOT = Path(__file__).resolve().parents[1]
VERSION = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]


def test_the_version_is_a_release_version():
    assert re.fullmatch(r"\d+\.\d+\.\d+", VERSION), VERSION


def test_the_package_reports_it():
    assert piloto.__version__ == VERSION



def test_the_mac_app_carries_it():
    plist = ROOT / "app" / "Resources" / "Piloto-Info.plist"
    if not plist.exists():
        pytest.skip("no Mac app in this tree")
    assert plistlib.loads(plist.read_bytes())["CFBundleShortVersionString"] == VERSION


def test_the_mac_app_shows_it_in_settings():
    swift = ROOT / "app" / "Sources" / "PilotoCore" / "Protocol.swift"
    if not swift.exists():
        pytest.skip("no Mac app in this tree")
    text = swift.read_text(encoding="utf-8")
    assert re.findall(r'public static let version = "([^"]+)"', text) == [VERSION]
    # The hello's client name carries MAJOR.MINOR only.
    major_minor = ".".join(VERSION.split(".")[:2])
    assert re.findall(r'public static let clientName = "Piloto\.app/([^"]+)"', text) == [major_minor]

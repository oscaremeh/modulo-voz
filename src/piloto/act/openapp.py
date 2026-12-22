"""`open "App"` for the terminal runner on macOS.

The Piloto app client opens apps itself; the terminal had only Spotlight,
and answering a terminal confirmation closes Spotlight before the Return
arrives. Here a name is matched to one installed app, checked against the
blocked list again by its real name and bundle id (a localized or renamed
name must not get past it), opened with a fixed argv, and read back: it
counts as opened only once that app is frontmost. Apps only: no links, no
paths, no folders.
"""

from __future__ import annotations

import plistlib
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable

from ..safety import blocked_apps
from .focus import OPEN, FrontApp, MacFrontApp

APP_DIRS = (
    Path("/Applications"),
    Path("/Applications/Utilities"),
    Path("/System/Applications"),
    Path("/System/Applications/Utilities"),
    Path("/System/Cryptexes/App/System/Applications"),
    Path("/System/Library/CoreServices"),
    Path.home() / "Applications",
)
# Names are matched in these languages, besides the app's file name.
LANGUAGES = ("es", "es_419", "es_MX", "es-419", "es-MX", "en")
NAME_KEYS = ("CFBundleDisplayName", "CFBundleName")
# How long the app has to become frontmost.
OPEN_TIMEOUT_S = 10.0
OPEN_POLL_S = 0.1


class OpenError(Exception):
    """Why nothing was opened, or why the app is not in front."""


@dataclass(frozen=True)
class App:
    path: Path
    name: str
    bundle: str
    names: frozenset[str]


@dataclass(frozen=True)
class Opened:
    name: str
    pid: int


def _plist(path: Path) -> dict:
    try:
        with path.open("rb") as f:
            data = plistlib.load(f)
    except Exception:
        return {}
    return data if isinstance(data, dict) else {}


def read_app(path: Path) -> App | None:
    """The app at `path` with every name it answers to, None without a bundle id."""
    contents = path / "Contents"
    info = _plist(contents / "Info.plist")
    bundle = info.get("CFBundleIdentifier")
    if not isinstance(bundle, str) or not bundle:
        return None
    table = _plist(contents / "Resources" / "InfoPlist.loctable")
    found = [path.stem]
    for source in (info, *(table.get(lang) for lang in LANGUAGES)):
        if isinstance(source, dict):
            found += [source.get(k) for k in NAME_KEYS]
    for lang in LANGUAGES:
        strings = _plist(contents / "Resources" / f"{lang}.lproj" / "InfoPlist.strings")
        found += [strings.get(k) for k in NAME_KEYS]
    names = frozenset(blocked_apps.normalize(n) for n in found if isinstance(n, str) and n.strip())
    return App(path, path.stem, bundle, names)


def installed_apps(dirs: Iterable[Path] = APP_DIRS) -> list[App]:
    apps: dict[str, App] = {}
    for folder in dirs:
        try:
            paths = sorted(folder.glob("*.app"))
        except OSError:
            continue
        for path in paths:
            app = read_app(path)
            if app is not None:
                apps.setdefault(app.bundle.lower(), app)
    return list(apps.values())


def find_app(name: str, apps: Iterable[App]) -> App:
    """The one app called `name`; "Chrome" also finds "Google Chrome" when no
    other app ends that way. Raises OpenError otherwise."""
    wanted = blocked_apps.normalize(name).removesuffix(".app").strip()
    if not wanted or "/" in wanted or ":" in wanted:
        raise OpenError("open takes the name of an installed app here, not a link or a path")
    apps = list(apps)
    hits = [a for a in apps if wanted in a.names] or [
        a for a in apps if any(n.endswith(" " + wanted) for n in a.names)
    ]
    if not hits:
        raise OpenError(f'no installed app is called "{name}"')
    if len(hits) > 1:
        raise OpenError(f'more than one app is called "{name}": ' + ", ".join(sorted(a.name for a in hits)))
    return hits[0]


class MacOpener:
    def __init__(
        self,
        front: FrontApp | None = None,
        apps: Callable[[], list[App]] = installed_apps,
        run: Callable[..., subprocess.CompletedProcess] = subprocess.run,
        timeout_s: float = OPEN_TIMEOUT_S,
        poll_s: float = OPEN_POLL_S,
        sleep: Callable[[float], None] = time.sleep,
    ):
        self.front = front or MacFrontApp()
        self.apps = apps
        self.run = run
        self.timeout_s = timeout_s
        self.poll_s = poll_s
        self.sleep = sleep

    def open(self, name: str, stopped: Callable[[], bool] = lambda: False) -> Opened:
        app = find_app(name, self.apps())
        for known in (app.bundle, app.path.name, *app.names):
            why = blocked_apps.open_refusal(known)
            if why is not None:
                raise OpenError(why)
        if stopped():
            raise OpenError("stopped by kill switch")
        try:
            done = self.run([OPEN, "-a", str(app.path)], capture_output=True, text=True, timeout=10, check=False)
        except Exception as exc:
            raise OpenError(f'"{app.name}" could not be opened') from exc
        if done.returncode != 0:
            raise OpenError(f'"{app.name}" could not be opened')
        for _ in range(max(1, round(self.timeout_s / self.poll_s))):
            if stopped():
                raise OpenError("stopped by kill switch")
            pid = self.front.front_pid()
            if pid is not None and (self.front.bundle_id(pid) or "").lower() == app.bundle.lower():
                return Opened(self.front.app_name(pid) or app.name, pid)
            self.sleep(self.poll_s)
        raise OpenError(f'"{app.name}" did not come to the front')


def make_opener() -> MacOpener | None:
    return MacOpener() if sys.platform == "darwin" else None

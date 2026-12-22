"""Apps Piloto never opens or acts in: they run code, touch disks, show
passwords or change what other apps may do.

Terminals (Terminal, iTerm, Warp, Ghostty...), script and automation tools
(Script Editor, Automator, Shortcuts), code editors, Keychain Access, Disk
Utility, Activity Monitor and Console, and System Settings' Privacy &
Security panes. Code editors and SSH clients count because they hold a
terminal (VS Code, Cursor, Zed, Sublime Text, Windsurf, BBEdit, JetBrains,
Termius). The safety gate refuses (deny, never ask) `open` of one of
them, of a file that would run in one (a .command or .sh script, a workflow),
and any input line while one is in front.

Names compare without case, accents or extra spaces, and also without
spaces ("Script Editor" = "scripteditor"); a path counts by its last part,
without ".app"; a bundle id by itself, its last part and that part before a
dash ("dev.warp.Warp-Stable" -> "warp"). The names macOS shows in other
languages count too ("终端", "Kurzbefehle", "Moniteur d'activité"; see
blocked_names_localized).

Spotlight and other launchers open an app from its name: typing a blocked
app's name, or the start of one, in a launcher is refused too
(launcher_refusal).
"""

from __future__ import annotations

import re
import unicodedata
from typing import Iterable

from .blocked_names_localized import LOCALIZED_BLOCKED, LOCALIZED_SETTINGS

REASON = "Esa app no la abro ni la manejo por seguridad"
PRIVACY_REASON = "Los ajustes de Privacidad y seguridad no los toco por seguridad"

BLOCKED_NAMES = frozenset(
    {
        "terminal",
        "iterm",
        "iterm2",
        "script editor",
        "editor de scripts",
        "automator",
        "shortcuts",
        "atajos",
        "keychain access",
        "acceso a llaveros",
        "llavero",
        "llaveros",
        "keychain",
        "passwords",
        "contrasenas",
        "console",
        "consola",
        "warp",
        "ghostty",
        "alacritty",
        "kitty",
        "hyper",
        "wezterm",
        "tabby",
        "xcode",
        "visual studio code",
        "code",
        "vscode",
        "vscodium",
        "cursor",
        "disk utility",
        "utilidad de discos",
        "activity monitor",
        "monitor de actividad",
    }
)
_ALL_BLOCKED = BLOCKED_NAMES | LOCALIZED_BLOCKED
_BLOCKED_NO_SPACES = frozenset(n.replace(" ", "") for n in _ALL_BLOCKED)

# Code editors and SSH clients by name, split by whether the name is also an
# ordinary word or the start of one ("windsurf en Cancún", "golandrinas",
# "sublime"): in a launcher those count only when they are all of the text,
# the others also at its start.
EDITOR_NAMES = frozenset(
    {
        "vs code",
        "sublime text",
        "bbedit",
        "termius",
        "intellij",
        "intellij idea",
        "pycharm",
        "webstorm",
        "clion",
        "rubymine",
        "phpstorm",
        "datagrip",
        "rustrover",
        "android studio",
    }
)
EDITOR_WORDS = frozenset({"zed", "sublime", "windsurf", "goland", "rider", "fleet"})
_EDITORS_NO_SPACES = frozenset(n.replace(" ", "") for n in EDITOR_NAMES | EDITOR_WORDS)
# What an app's file or menu name adds to those: "PyCharm Community Edition",
# "Zed Preview", "Windsurf - Next", "Code - Insiders", "Sublime Text 4",
# "PyCharm 2024.3". Any other word after the name is not the app.
_EDITOR_APP = re.compile(
    r"^(?:jetbrains )?(?:"
    + "|".join(
        re.escape(n).replace(r"\ ", " ?")
        for n in sorted(EDITOR_NAMES | EDITOR_WORDS | {"visual studio code", "code", "vscodium"}, key=len, reverse=True)
    )
    + r")(?:[ \-]*\b(?:insiders?|preview|nightly|dev|next|beta|eap|ce|edu|community|professional|ultimate|"
    r"edition|\d+(?:\.\d+)*))*$"
)

# Code editors by bundle id. The gate's rule for Return in an editor reads the
# same list (gate.CODE_EDITOR_APPS), so an editor known there is blocked here.
CODE_EDITOR_BUNDLES = frozenset(
    {
        "com.apple.dt.xcode",
        "com.microsoft.vscode",
        "com.todesktop.230313mzl4w4u92",  # Cursor
        "com.jetbrains.intellij",
        "com.jetbrains.intellij.ce",
        "com.jetbrains.pycharm",
        "com.jetbrains.pycharm.ce",
        "com.jetbrains.webstorm",
        "com.jetbrains.goland",
        "com.jetbrains.clion",
        "com.jetbrains.rider",
        "com.jetbrains.rubymine",
        "com.jetbrains.phpstorm",
        "com.jetbrains.datagrip",
        "com.jetbrains.rustrover",
        "com.google.android.studio",
        "com.sublimetext.3",
        "com.sublimetext.4",
    }
)

BLOCKED_BUNDLES = CODE_EDITOR_BUNDLES | frozenset(
    {
        "com.apple.terminal",
        "com.googlecode.iterm2",
        "com.apple.scripteditor2",
        "com.apple.scripteditor",
        "com.apple.automator",
        "com.apple.shortcuts",
        "com.apple.keychainaccess",
        "com.apple.passwords",
        "com.apple.console",
        "com.apple.diskutility",
        "com.apple.activitymonitor",
        "com.microsoft.vscodeinsiders",
        "com.vscodium",
        "com.sublimetext.2",
        "dev.zed.zed",
        "dev.zed.zed-preview",
        "dev.zed.zed-nightly",
        "dev.zed.zed-dev",
        "com.exafunction.windsurf",
        "com.exafunction.windsurf-next",
        "com.barebones.bbedit",
        "com.jetbrains.pycharm.edu",
        "com.termius.mac",
        "com.termius-dmg.mac",
        "com.termius-beta.mac",
        "dev.warp.warp-stable",
        "dev.warp.warp",
        "com.mitchellh.ghostty",
        "org.alacritty",
        "io.alacritty",
        "net.kovidgoyal.kitty",
        "co.zeit.hyper",
        "com.github.wez.wezterm",
    }
)

# Files that run code (in Terminal or another runner) when opened.
RUNS_CODE = (
    ".command",
    ".tool",
    ".sh",
    ".zsh",
    ".bash",
    ".terminal",
    ".scpt",
    ".scptd",
    ".applescript",
    ".workflow",
    ".shortcut",
)

SETTINGS_NAMES = frozenset(
    {
        "system settings",
        "system preferences",
        "ajustes del sistema",
        "configuracion del sistema",
        "preferencias del sistema",
        "configuracion",
    }
)
SETTINGS_BUNDLES = frozenset({"com.apple.systempreferences", "com.apple.settings"})

# Privacy & Security and the panes under it, in English and Spanish.
PRIVACY = re.compile(
    r"privacy|privacidad|privacysecurity|security\.prefpane|"
    r"full disk access|acceso total al disco|accessibility|accesibilidad|"
    r"screen (?:and system audio )?recording|grabacion de (?:la )?pantalla|"
    r"input monitoring|monitorizacion de (?:la )?entrada|automation|automatizacion|"
    r"developer tools|herramientas de desarrollo|"
    r"app management|gestion de apps|"
    r"filevault|gatekeeper|"
    r"security (?:&|and) privacy|seguridad y privacidad"
)

_BUNDLE = re.compile(r"^[a-z0-9][a-z0-9\-]*(\.[a-z0-9][a-z0-9\-]*)+$")


def normalize(name: str) -> str:
    """Lower case, no accents, single spaces."""
    plain = unicodedata.normalize("NFKD", name).replace("\u2019", "'").replace("\u2018", "'")
    # No accents and no invisible marks (soft hyphen, zero-width space).
    plain = "".join(c for c in plain if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(plain.lower().split())


def _strip_quotes(name: str) -> str:
    return name.strip().strip("\"'“”‘’«»").strip()


def keys(name: str) -> list[str]:
    """Comparable forms of a name: a path's last part without ".app", and for
    a bundle id the id, its last part and that part before a dash."""
    base = normalize(_strip_quotes(name)).rstrip("/ ")
    if base.startswith("file://"):
        base = base[7:]
    base = base.rsplit("/", 1)[-1].strip()
    if base.endswith(".app"):
        base = base[:-4].strip()
    out = [base]
    if _BUNDLE.match(base):
        last = base.rsplit(".", 1)[-1]
        out += [last, last.split("-", 1)[0]]
    return out


def is_blocked_app(name: str | None) -> bool:
    """An app (name, path or bundle id) Piloto never opens or acts in."""
    if not isinstance(name, str) or not name.strip():
        return False
    ks = keys(name)
    if ks[0] in BLOCKED_BUNDLES:
        return True
    return any(
        k in _ALL_BLOCKED or k.replace(" ", "") in _BLOCKED_NO_SPACES or _EDITOR_APP.match(k) is not None
        for k in ks
        if k
    )


def is_settings(name: str | None) -> bool:
    if not isinstance(name, str) or not name.strip():
        return False
    ks = keys(name)
    return ks[0] in SETTINGS_BUNDLES or ks[0] in SETTINGS_NAMES or ks[0] in LOCALIZED_SETTINGS


def mentions_privacy(text: str | None) -> bool:
    return isinstance(text, str) and bool(PRIVACY.search(normalize(text)))


def open_refusal(target: str | None) -> str | None:
    """Why `open <target>` is refused, or None."""
    if not isinstance(target, str) or not target.strip():
        return None
    name = _strip_quotes(target)
    low = normalize(name)
    if low.startswith(("x-apple.systempreferences", "x-apple-systempreferences")):
        return PRIVACY_REASON if mentions_privacy(low) else None
    if re.match(r"^(?:https?|mailto):", low):
        # A web link or mail address names no app (other schemes are
        # refused when the line is read).
        return None
    if is_blocked_app(name):
        return f"{REASON}: {name}"
    if low.rstrip("/").endswith(RUNS_CODE):
        return f"{REASON}: {name} ejecuta código"
    if mentions_privacy(low) and (
        is_settings(low.split(">")[0].split("›")[0].strip()) or "settings" in low or "ajustes" in low
        or low in ("privacy & security", "privacy and security", "privacidad y seguridad")
        or ".prefpane" in low
        or "privacysecurity" in low
    ):
        return PRIVACY_REASON
    return None


def front_refusal(apps: Iterable[str | None], texts: Iterable[str | None] = ()) -> str | None:
    """Why no input line may run with `apps` in front (any of the names or
    bundle ids the brain has for the app input goes to), or None. `texts`:
    what the line lands on (the element under it, its dialog); in System
    Settings a Privacy & Security target is refused."""
    apps = [a for a in apps if isinstance(a, str) and a.strip()]
    for a in apps:
        if is_blocked_app(a):
            return f"{REASON}: {a}"
    if any(is_settings(a) for a in apps) and any(mentions_privacy(t) for t in texts):
        return PRIVACY_REASON
    return None


# Launchers that open an app from its typed name.
LAUNCHER_BUNDLES = frozenset(
    {"com.apple.spotlight", "com.raycast.macos", "com.runningwithcrayons.alfred", "com.apple.launchpad.launcher"}
)
LAUNCHER_WORDS = re.compile(r"\b(?:spotlight|raycast|alfred|launchpad)\b")
# Shortest typed start of a name that counts: Spotlight opens Terminal
# from "ter" and Return.
_MIN_PREFIX = 3
# Words Spotlight also finds a terminal by.
LAUNCHER_ONLY = frozenset({"shell", "zsh", "bash", "commandline", "lineadecomandos", "tty"})
# A name this long at the start of the text still finds the app.
_LONG_NAMES = frozenset(
    n for n in _BLOCKED_NO_SPACES | {e.replace(" ", "") for e in EDITOR_NAMES} if len(n) >= 4
)


def is_launcher(name: str | None) -> bool:
    """An app or element (name, bundle id) that opens apps from a typed name."""
    if not isinstance(name, str) or not name.strip():
        return False
    low = normalize(name)
    return low in LAUNCHER_BUNDLES or bool(LAUNCHER_WORDS.search(low))


def names_blocked_app(text: str | None) -> bool:
    """Typed launcher text that would find a blocked app: its name (any
    language, with or without spaces or ".app") or the start of one."""
    if not isinstance(text, str):
        return False
    t = normalize(_strip_quotes(text.replace("\n", " ").replace("\r", " ")))
    if not t:
        return False
    if is_blocked_app(t):
        return True
    flat = t.replace(" ", "")
    if flat in LAUNCHER_ONLY or any(flat.startswith(n) for n in _LONG_NAMES):
        # "terminal.app", "terminal tab": Spotlight still lists the app.
        return True
    if len(flat) < (_MIN_PREFIX if flat.isascii() else 2):
        return False
    return any(n.startswith(flat) for n in _BLOCKED_NO_SPACES | _EDITORS_NO_SPACES) or any(
        n.startswith(t) for n in _ALL_BLOCKED
    )


def launcher_refusal(typed: str | None) -> str | None:
    """Why typing `typed` (all the text typed in the launcher so far) is
    refused, or None."""
    if names_blocked_app(typed):
        return f"{REASON}: {_strip_quotes(typed or '').strip()} (Spotlight)"
    return None

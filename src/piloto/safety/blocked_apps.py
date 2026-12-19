"""Apps Piloto never opens or acts in: they run code, touch disks, show
passwords or change what other apps may do.

Terminals (Terminal, iTerm, Warp, Ghostty...), script and automation tools
(Script Editor, Automator, Shortcuts), code editors, Keychain Access, Disk
Utility, Activity Monitor and Console, and System Settings' Privacy &
Security panes. The safety gate refuses (deny, never ask) `open` of one of
them, of a file that would run in one (a .command or .sh script, a workflow),
and any input line while one is in front.

Names compare without case, accents or extra spaces, and also without
spaces ("Script Editor" = "scripteditor"); a path counts by its last part,
without ".app"; a bundle id by itself, its last part and that part before a
dash ("dev.warp.Warp-Stable" -> "warp").
"""

from __future__ import annotations

import re
import unicodedata
from typing import Iterable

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
_BLOCKED_NO_SPACES = frozenset(n.replace(" ", "") for n in BLOCKED_NAMES)

BLOCKED_BUNDLES = frozenset(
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
        "com.apple.dt.xcode",
        "com.microsoft.vscode",
        "com.microsoft.vscodeinsiders",
        "com.vscodium",
        "com.todesktop.230313mzl4w4u92",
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
    plain = unicodedata.normalize("NFKD", name)
    plain = "".join(c for c in plain if not unicodedata.combining(c))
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
    return any(k in BLOCKED_NAMES or k.replace(" ", "") in _BLOCKED_NO_SPACES for k in ks if k)


def is_settings(name: str | None) -> bool:
    if not isinstance(name, str) or not name.strip():
        return False
    ks = keys(name)
    return ks[0] in SETTINGS_BUNDLES or ks[0] in SETTINGS_NAMES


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

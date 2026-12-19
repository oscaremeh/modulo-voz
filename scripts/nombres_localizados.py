"""Write src/piloto/safety/blocked_names_localized.py: every name macOS
shows for the blocked apps (and System Settings) in every language.

Reads each app's InfoPlist.loctable (or <lang>.lproj/InfoPlist.strings).
Run on a Mac: python3 scripts/nombres_localizados.py
"""
from __future__ import annotations

import plistlib
import unicodedata
from pathlib import Path

ROOTS = [Path("/System/Applications"), Path("/System/Applications/Utilities"),
         Path("/System/Library/CoreServices/Applications"), Path("/Applications"),
         Path("/Applications/Utilities")]
BLOCKED = ["Terminal", "Script Editor", "Automator", "Shortcuts", "Keychain Access",
           "Passwords", "Console", "Disk Utility", "Activity Monitor"]
SETTINGS = ["System Settings"]
KEYS = ("CFBundleDisplayName", "CFBundleName")
OUT = Path(__file__).resolve().parents[1] / "src/piloto/safety/blocked_names_localized.py"


def normalize(name: str) -> str:
    plain = unicodedata.normalize("NFKD", name).replace("\u2019", "'").replace("\u2018", "'")
    # No accents and no invisible marks (soft hyphen, zero-width space).
    plain = "".join(c for c in plain if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(plain.lower().split())


def find(app: str) -> Path | None:
    for r in ROOTS:
        p = r / f"{app}.app"
        if p.exists():
            return p
    return None


def names(app: Path) -> set[str]:
    res = app / "Contents/Resources"
    out: set[str] = set()
    table = res / "InfoPlist.loctable"
    if table.exists():
        for strings in plistlib.loads(table.read_bytes()).values():
            if isinstance(strings, dict):
                out |= {v for k, v in strings.items() if k in KEYS and isinstance(v, str)}
    for f in res.glob("*.lproj/InfoPlist.strings"):
        try:
            data = plistlib.loads(f.read_bytes())
        except Exception:
            continue
        out |= {v for k, v in data.items() if k in KEYS and isinstance(v, str)}
    return {n for n in (normalize(x) for x in out) if n}


def collect(apps: list[str]) -> set[str]:
    found: set[str] = set()
    for a in apps:
        p = find(a)
        if p is None:
            print(f"no encontré {a}.app")
            continue
        n = names(p)
        print(f"{a}: {len(n)} nombres")
        found |= n
    return found


def main() -> None:
    blocked, settings = collect(BLOCKED), collect(SETTINGS)
    body = ['"""Names macOS shows for the blocked apps and System Settings in every',
            'language, lower case and without accents. Made by',
            'scripts/nombres_localizados.py from the apps\' InfoPlist.loctable."""', "",
            "LOCALIZED_BLOCKED = frozenset(", "    {"]
    body += [f"        {n!r}," for n in sorted(blocked)]
    body += ["    }", ")", "", "LOCALIZED_SETTINGS = frozenset(", "    {"]
    body += [f"        {n!r}," for n in sorted(settings)]
    body += ["    }", ")", ""]
    OUT.write_text("\n".join(body), encoding="utf-8")
    print(f"escribí {OUT} ({len(blocked)} + {len(settings)})")


if __name__ == "__main__":
    main()

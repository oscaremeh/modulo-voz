"""What Piloto.app itself is missing, for `piloto doctor`.

`piloto doctor` runs in a terminal, and macOS gives that terminal its own
permissions. After an install done by an AI agent, the grants often end up
on the terminal while Piloto.app has none, and the app "does not take
input". The app records its own grants in
~/Library/Application Support/Piloto/readiness.json (written by
PilotoCore/InputReadiness.swift at launch and on each request: no keys, no
request text). This module reads that file and words the fixes for the app,
not for the terminal, in Spanish, with the pane names System Settings shows.

A permission that could not be read is never reported as fine: it is a fix
that says how to check it by hand.
"""

from __future__ import annotations

import json
import platform
import time
from datetime import datetime
from pathlib import Path

STATUS_FILE = Path("Library/Application Support/Piloto/readiness.json")
# Where Piloto.app can be: /Applications, ~/Applications (relative = under the
# home folder), and app/build/ in this folder, where ./instalar.sh leaves it.
REPO_BUILD = Path(__file__).resolve().parents[2] / "app" / "build" / "Piloto.app"
APP_PLACES = (Path("/Applications/Piloto.app"), Path("Applications/Piloto.app"), REPO_BUILD)
APP_NAME = "Módulo Piloto"  # how the app is listed in System Settings
SETTINGS = "Ajustes del Sistema > Privacidad y seguridad"
SETTINGS_URL = "x-apple.systempreferences:com.apple.preference.security?"

SCREEN_PANE = "Grabación de pantalla y audio del sistema"
MIC_PANE = "Micrófono"
INPUT_PANE = "Monitoreo de entrada"
ACCESSIBILITY_PANE = "Accesibilidad"
# macOS 27.3 moved control of other apps here (PilotoCore/ControlPermission.swift).
OVERRIDE_PANE = "System & App Protection Override"


def control_pane(mac_version: str | None = None) -> str:
    """The System Settings page for Accessibility on this macOS (27.3 renamed it)."""
    version = platform.mac_ver()[0] if mac_version is None else mac_version
    try:
        parts = [int(p) for p in (version.split(".") + ["0"])[:2]]
    except ValueError:
        return ACCESSIBILITY_PANE
    major, minor = parts
    return OVERRIDE_PANE if major > 27 or (major == 27 and minor >= 3) else ACCESSIBILITY_PANE


def status_path(home: Path | None = None) -> Path:
    return (home or Path.home()) / STATUS_FILE


def installed_app(home: Path | None = None) -> Path | None:
    """Piloto.app in /Applications, ~/Applications or app/build/, else None."""
    home = home or Path.home()
    for place in APP_PLACES:
        path = place if place.is_absolute() else home / place
        if path.is_dir():
            return path
    return None


def read_status(path: Path) -> dict | None:
    """The app's last check, or None when missing or not readable as one."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or data.get("version") != 1:
        return None
    needed = {"checked_at": str, "screen_recording": bool, "accessibility": bool, "microphone": str}
    if any(not isinstance(data.get(k), t) for k, t in needed.items()):
        return None
    return data


def _age(checked_at: str, now: float) -> str:
    try:
        then = datetime.fromisoformat(checked_at.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return "no se sabe cuándo"
    s = max(0, int(now - then))
    if s < 90:
        return "hace un momento"
    if s < 90 * 60:
        return f"hace {round(s / 60)} min"
    if s < 36 * 3600:
        return f"hace {round(s / 3600)} h"
    return f"hace {round(s / 86400)} días"


MIC_WORDS = {
    "allowed": "ok",
    "not-asked": "todavía no se pide (la app lo pide la primera vez que mantienes la tecla para hablar)",
    "denied": "NEGADO",
    "restricted": "restringido en esta Mac",
}
UNREAD = "NO SE PUDO LEER"
ROW = 21  # width of the permission name column ("Grabación de pantalla")


def _row(name: str, value: str) -> str:
    return f"  {name:<{ROW}} {value}"


def _open(pane_id: str) -> str:
    return f"Atajo: open '{SETTINGS_URL}{pane_id}'"


def _same_app(a: str | None, b: Path | None) -> bool:
    if not a or b is None:
        return True
    try:
        return Path(a).resolve() == b.resolve()
    except OSError:
        return a == str(b)


def report(
    status: dict | None, app: Path | None, now: float | None = None, mac_version: str | None = None
) -> tuple[list[str], list[str]]:
    """(lines to print, fixes) for Piloto.app's own permissions."""
    now = time.time() if now is None else now
    control = control_pane(mac_version)
    names = ("Accesibilidad", "Grabación de pantalla", "Micrófono", "Monitoreo de entrada")
    if status is None:
        if app is None:
            # Not a fix: piloto run in this terminal works without the app. The
            # last line of doctor says the app was not checked (cli.all_good_line).
            return [
                "Permisos de Piloto.app: no encontré la app en /Applications, ~/Applications ni en app/build/ "
                "de esta carpeta, así que no revisé sus permisos. Si la quieres usar, corre ./instalar.sh "
                "(la deja en app/build/Piloto.app) y ábrela una vez."
            ], []
        lines = [f"Permisos de Piloto.app ({app}): la app todavía no los ha guardado, así que no los pude leer."]
        lines += [_row(n, UNREAD) for n in names]
        return lines, [
            f'Abre Piloto.app una vez (open "{app}") para que guarde sus permisos y vuelve a correr '
            "piloto doctor. Los permisos de arriba son de esta Terminal, no de Piloto.app."
        ]

    where = status.get("app_path") or (str(app) if app else "Piloto.app")
    lines = [f"Permisos de Piloto.app (los guardó la app {_age(status['checked_at'], now)}; {where}):"]
    screen_ok = status["screen_recording"] or status.get("screen_frames_seen") is True
    lines.append(_row("Accesibilidad", "ok" if status["accessibility"] else "FALTA"))
    lines.append(_row("Grabación de pantalla", "ok" if screen_ok else "FALTA"))
    lines.append(_row("Micrófono", MIC_WORDS.get(status["microphone"], status["microphone"])))
    listen = status.get("input_monitoring")
    if not isinstance(listen, bool):
        listen = None
    lines.append(_row("Monitoreo de entrada", UNREAD if listen is None else ("ok" if listen else "FALTA")))
    talk = status.get("talk_shortcut_problem")
    lines.append(_row("Atajo para hablar", "ok" if not talk else "NO FUNCIONA: " + str(talk)))

    fixes = []
    if not _same_app(status.get("app_path"), app):
        fixes.append(
            f"Estos permisos los guardó otra copia de Piloto.app ({where}), no la que encontré en {app}. "
            f'Abre esta copia una vez (open "{app}") y vuelve a correr piloto doctor; macOS da los permisos '
            "a cada copia por separado."
        )
    tail = f"activa {APP_NAME} (no tu Terminal) y luego cierra y vuelve a abrir {APP_NAME}."
    if not status["accessibility"]:
        fixes.append(
            f"A Piloto.app le falta {control}: no puede leer ni usar otras apps, así que no manda tu pantalla "
            f"ni hace clic ni escribe. Abre {SETTINGS} > {control}, {tail} Si ya está activado, quita "
            f"{APP_NAME} con - y agrega esta copia con +. {_open('Privacy_Accessibility')}"
        )
    if not screen_ok:
        fixes.append(
            f"A Piloto.app le falta Grabación de pantalla: no puede ver tu pantalla. Abre {SETTINGS} > "
            f"{SCREEN_PANE}, {tail} Si ya está activado, quita {APP_NAME} con - y agrega esta copia con +. "
            f"{_open('Privacy_ScreenCapture')}"
        )
    if status["microphone"] == "denied":
        fixes.append(
            f"A Piloto.app le falta el Micrófono: no te puede oír. Abre {SETTINGS} > {MIC_PANE} y activa "
            f"{APP_NAME}, o mejor escribe lo que necesitas. {_open('Privacy_Microphone')}"
        )
    elif status["microphone"] == "restricted":
        fixes.append(
            "El Micrófono está restringido en esta Mac (por un perfil o por Tiempo en pantalla), así que "
            "Piloto.app no te puede oír. Escribe lo que necesitas."
        )
    if listen is None:
        fixes.append(
            "No pude leer el permiso de Monitoreo de entrada de Piloto.app (esta copia de la app no lo "
            f"reporta). Revísalo a mano: abre {SETTINGS} > {INPUT_PANE} y confirma que {APP_NAME} esté "
            "activado. Sin él, la app no nota la tecla para hablar ni se detiene cuando tocas el mouse o el "
            f"teclado. Una copia nueva de la app lo reporta sola al abrirla. {_open('Privacy_ListenEvent')}"
        )
    elif not listen:
        fixes.append(
            "A Piloto.app le falta Monitoreo de entrada: no nota la tecla para hablar ni se detiene cuando "
            f"tocas el mouse o el teclado. Abre {SETTINGS} > {INPUT_PANE}, {tail} "
            f"{_open('Privacy_ListenEvent')}"
        )
    if talk:
        fixes.append(
            f"El atajo para hablar de Piloto.app no funciona: {talk} Elige otro en Piloto > Ajustes > Atajos."
        )
    return lines, fixes


def check(home: Path | None = None, now: float | None = None) -> tuple[list[str], list[str], bool]:
    """(lines, fixes, the app is installed or has recorded a check)."""
    app = installed_app(home)
    status = read_status(status_path(home))
    if app is None and status is not None and status.get("app_path"):
        # The copy that wrote the file, wherever it is (another clone, a moved app).
        recorded = Path(status["app_path"])
        app = recorded if recorded.is_dir() else None
    lines, fixes = report(status, app, now)
    return lines, fixes, app is not None or status is not None

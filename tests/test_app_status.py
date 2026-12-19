"""`piloto doctor` reports Piloto.app's own permissions, not only the terminal's.

X, 16 Dec: an AI agent installed Piloto and then it "does not take input".
The agent ran `piloto doctor` in its terminal, which checked the terminal's
permissions and said to turn on the terminal. Piloto.app had none. The app
now records its own grants (readiness.json) and doctor words the fixes for it.
"""

import json
import sys
from pathlib import Path
from unittest.mock import AsyncMock

import pytest

from piloto import app_status, cli
from piloto.config import Config

NOW = 1_800_000_000.0  # 2027-01-15


def status(**over):
    base = {
        "version": 1,
        "checked_at": "2027-01-15T07:57:00Z",
        "app_path": "/Applications/Piloto.app",
        "screen_recording": True,
        "accessibility": True,
        "microphone": "allowed",
        "model_key": "saved",
        "provider": "OpenAI",
        "problems": [],
    }
    base.update(over)
    return base


def write(home, data):
    path = app_status.status_path(home)
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(data) if not isinstance(data, str) else data)
    return path


def test_all_allowed_reports_ok_and_no_fix(tmp_path):
    lines, fixes = app_status.report(status(input_monitoring=True), None, now=NOW, mac_version="27.2")
    assert fixes == []
    assert "los guardó la app hace 3 min; /Applications/Piloto.app" in lines[0]
    end = 2 + app_status.ROW
    rows = {line[2:end].strip(): line[end:].strip() for line in lines[1:]}
    assert rows == {
        "Accesibilidad": "ok",
        "Grabación de pantalla": "ok",
        "Micrófono": "ok",
        "Monitoreo de entrada": "ok",
        "Atajo para hablar": "ok",
    }


def test_missing_grants_name_piloto_not_the_terminal():
    s = status(screen_recording=False, accessibility=False, microphone="denied", input_monitoring=False)
    lines, fixes = app_status.report(s, None, now=NOW, mac_version="27.2")
    text = "\n".join(fixes)
    assert len(fixes) == 4
    settings = "Ajustes del Sistema > Privacidad y seguridad > "
    assert settings + "Accesibilidad, activa Módulo Piloto (no tu Terminal)" in text
    assert settings + "Grabación de pantalla y audio del sistema, activa Módulo Piloto" in text
    assert settings + "Micrófono y activa Módulo Piloto" in text
    assert settings + "Monitoreo de entrada, activa Módulo Piloto" in text
    assert "Privacy_ListenEvent" in text
    assert text.count("(no tu Terminal)") == 3
    assert "FALTA" in "\n".join(lines) and "NEGADO" in "\n".join(lines)


def test_accessibility_pane_follows_the_macos_version():
    s = status(accessibility=False, input_monitoring=True)
    _, old = app_status.report(s, None, now=NOW, mac_version="27.2.1")
    _, new = app_status.report(s, None, now=NOW, mac_version="27.3")
    assert "Privacidad y seguridad > Accesibilidad," in old[0]
    assert "Privacidad y seguridad > System & App Protection Override," in new[0]


def test_unread_input_monitoring_is_never_ok():
    """An app that does not report Monitoreo de entrada (older readiness.json):
    the row says it could not be read, and it is a fix, never "Todo bien"."""
    lines, fixes = app_status.report(status(), None, now=NOW)
    assert any(line.split()[:3] == ["Monitoreo", "de", "entrada"] and "NO SE PUDO LEER" in line for line in lines)
    assert len(fixes) == 1
    assert "No pude leer el permiso de Monitoreo de entrada" in fixes[0]
    assert "Ajustes del Sistema > Privacidad y seguridad > Monitoreo de entrada" in fixes[0]


def test_talk_shortcut_problem_is_a_fix():
    s = status(input_monitoring=True, talk_shortcut_problem="⌥Espacio ya lo usa otra app.")
    _, fixes = app_status.report(s, None, now=NOW)
    assert fixes == [
        "El atajo para hablar de Piloto.app no funciona: ⌥Espacio ya lo usa otra app. "
        "Elige otro en Piloto > Ajustes > Atajos."
    ]


def test_mic_not_asked_is_not_a_problem():
    lines, fixes = app_status.report(status(microphone="not-asked", input_monitoring=True), None, now=NOW)
    assert fixes == []
    assert any("todavía no se pide" in line for line in lines)


def test_a_screen_frame_proves_screen_recording():
    s = status(screen_recording=False, screen_frames_seen=True, input_monitoring=True)
    assert app_status.report(s, None, now=NOW)[1] == []


def test_installed_app_without_a_check_says_to_open_it_once(tmp_path, monkeypatch):
    monkeypatch.setattr(
        app_status, "APP_PLACES", (tmp_path / "nowhere/Piloto.app", Path("Applications/Piloto.app"))
    )
    assert app_status.installed_app(tmp_path) is None
    app = tmp_path / "Applications" / "Piloto.app"
    app.mkdir(parents=True)
    assert app_status.installed_app(tmp_path) == app
    lines, fixes = app_status.report(None, app, now=NOW)
    assert "la app todavía no los ha guardado" in lines[0]
    assert sum("NO SE PUDO LEER" in line for line in lines) == 4
    assert f'open "{app}"' in fixes[0] and "son de esta Terminal, no de Piloto.app" in fixes[0]


def test_the_app_the_installer_builds_is_found(tmp_path, monkeypatch):
    """Lupa, 18 Dec: right after ./instalar.sh the app is only in app/build/,
    and doctor said "not found", checked the terminal and said "All good"."""
    build = tmp_path / "repo/app/build/Piloto.app"
    monkeypatch.setattr(app_status, "APP_PLACES", (tmp_path / "Applications/Piloto.app", build))
    assert app_status.installed_app(tmp_path) is None
    build.mkdir(parents=True)
    lines, fixes, has_app = app_status.check(tmp_path, now=NOW)
    assert has_app and app_status.installed_app(tmp_path) == build
    assert str(build) in lines[0] and fixes and "Abre Piloto.app una vez" in fixes[0]


def test_the_default_places_include_this_folders_build():
    assert app_status.REPO_BUILD.parts[-3:] == ("app", "build", "Piloto.app")
    assert (app_status.REPO_BUILD.parents[2] / "src" / "piloto" / "app_status.py").is_file()


def test_a_status_from_another_copy_is_flagged(tmp_path):
    app = tmp_path / "Piloto.app"
    app.mkdir()
    s = status(app_path="/otra/copia/Piloto.app", input_monitoring=True)
    _, fixes = app_status.report(s, app, now=NOW)
    assert len(fixes) == 1 and "otra copia de Piloto.app (/otra/copia/Piloto.app)" in fixes[0]


def test_no_app_and_no_check_says_the_app_was_not_checked():
    lines, fixes = app_status.report(None, None, now=NOW)
    assert "no encontré la app" in lines[0] and "app/build/" in lines[0] and "./instalar.sh" in lines[0]
    assert fixes == []  # piloto run in this terminal works without the app
    assert "no encontré Piloto.app, así que no revisé sus permisos" in cli.all_good_line(False, True)


@pytest.mark.parametrize(
    "bad", ["not json", json.dumps([1]), json.dumps(status(version=2)), json.dumps(status(accessibility="yes"))]
)
def test_unreadable_or_foreign_files_are_ignored(tmp_path, bad):
    assert app_status.read_status(write(tmp_path, bad)) is None


def test_check_reads_the_file_from_home(tmp_path):
    write(tmp_path, status(screen_recording=False, input_monitoring=True))
    lines, fixes, has_app = app_status.check(tmp_path, now=NOW)
    assert has_app
    assert len(fixes) == 1 and "Grabación de pantalla" in fixes[0]


@pytest.mark.parametrize(
    ("ago", "words"), [(30, "hace un momento"), (3 * 3600, "hace 3 h"), (3 * 86400, "hace 3 días")]
)
def test_age_words(ago, words):
    assert app_status._age("2027-01-15T08:00:00Z", NOW + ago) == words


def test_doctor_fixes_leave_the_terminal_out_when_the_app_is_installed(monkeypatch):
    for k in ("OPENROUTER_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY"):
        monkeypatch.setenv(k, "x")
    perms = [("Screen Recording", "MISSING", ""), ("Accessibility", "MISSING", ""), ("Microphone", "DENIED", "")]
    cfg = Config()
    with_app = cli.doctor_fixes(perms, {"openrouter", "openai"}, set(), cfg, host_app="Ghostty", app_installed=True)
    assert with_app == []
    cli_only = cli.doctor_fixes(perms, {"openrouter", "openai"}, set(), cfg, host_app="Ghostty")
    assert len(cli_only) == 3 and "activa Ghostty" in "\n".join(cli_only)


def run_doctor(monkeypatch, capsys, tmp_path, app_status_data, perms):
    """`piloto doctor` with a stubbed host: the app's status file in tmp_path,
    the terminal's permissions `perms`, keys for the default model."""
    monkeypatch.setenv("OPENROUTER_API_KEY", "x")
    monkeypatch.setenv("OPENAI_API_KEY", "x")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x")
    write(tmp_path, app_status_data)
    real_check = app_status.check  # the conftest's, pinned to an empty home
    monkeypatch.setattr(app_status, "check", lambda: real_check(tmp_path))
    monkeypatch.setattr(cli, "_config_from_args", lambda args: Config())
    monkeypatch.setattr(cli, "_perm_checks", lambda: perms)
    monkeypatch.setattr(cli, "_local_servers", AsyncMock(return_value=[]))
    monkeypatch.setattr(cli, "_port_open", lambda *args: True)
    monkeypatch.setattr(cli, "_port_owner", lambda port: "python -m piloto.cli serve (pid 1)")
    monkeypatch.setattr(cli, "app_selection", lambda: ("OpenAI", True))
    monkeypatch.setattr(cli, "_host_app", lambda: "Ghostty")
    monkeypatch.setattr(cli, "agent_accounts_check", lambda: [])
    for check in ("pointer_check", "voice_check", "chatgpt_plan_check"):
        monkeypatch.setattr(cli, check, lambda cfg: ("ok", None))
    from piloto.capture import displays

    monkeypatch.setattr(displays, "list_displays", lambda: [])
    monkeypatch.setattr(displays, "cursor_position", lambda: (0, 0))
    assert cli.main(["doctor"]) == 0
    return capsys.readouterr().out


@pytest.mark.skipif(sys.platform != "darwin", reason="Piloto.app is macOS only")
def test_doctor_prints_the_app_section_and_demotes_terminal_rows(monkeypatch, capsys, tmp_path):
    out = run_doctor(
        monkeypatch,
        capsys,
        tmp_path,
        status(accessibility=False, input_monitoring=True),
        [("Screen Recording", "MISSING", "capture")],
    )
    # Doctor wraps to the terminal width, and the public CLI name is longer.
    flat = " ".join(out.split())
    assert "Permisos de Ghostty, la app de esta Terminal (solo cuentan para piloto run aquí" in flat
    assert "Grabación de pantalla FALTA" in flat
    assert "Permisos de Piloto.app (los guardó la app" in flat
    fixes = flat.split("Por arreglar (")[1]
    assert "A Piloto.app le falta Accesibilidad" in fixes
    assert "activa Ghostty" not in fixes
    assert "Nota (solo para piloto run en esta Terminal; Piloto.app no lo necesita)" in flat


@pytest.mark.skipif(sys.platform != "darwin", reason="Piloto.app is macOS only")
def test_app_ready_but_terminal_not_points_to_the_app_not_the_cli_run(monkeypatch, capsys, tmp_path):
    """With the app ready and the terminal lacking grants, doctor said
    "All good. Try ... piloto run", which fails in that terminal and sends people back to granting it."""
    out = run_doctor(
        monkeypatch, capsys, tmp_path, status(input_monitoring=True), [("Screen Recording", "MISSING", "capture")]
    )
    assert "Por arreglar (" not in out
    assert "Todo bien. Prueba un pedido en Piloto.app" in out
    assert "piloto run --text" not in out.split("Todo bien.")[1]


@pytest.mark.skipif(sys.platform != "darwin", reason="Piloto.app is macOS only")
def test_app_and_terminal_ready_offer_both(monkeypatch, capsys, tmp_path):
    out = run_doctor(
        monkeypatch, capsys, tmp_path, status(input_monitoring=True), [("Screen Recording", "ok", "capture")]
    )
    line = " ".join(out.split("Todo bien.")[1].split())
    assert "Prueba un pedido en Piloto.app" in line and "Desde esta Terminal:" in line
    assert "piloto run --text" in line


@pytest.mark.skipif(sys.platform != "darwin", reason="Piloto.app is macOS only")
def test_doctor_never_says_all_good_when_the_app_permissions_are_unread(monkeypatch, capsys, tmp_path):
    out = run_doctor(monkeypatch, capsys, tmp_path, status(), [("Screen Recording", "ok", "capture")])
    assert "Todo bien" not in out
    assert "NO SE PUDO LEER" in out and "Por arreglar (1)" in out


def test_all_good_line():
    assert cli.all_good_line(False, True).startswith("Todo bien para piloto run en esta Terminal")
    assert cli.all_good_line(False, True).endswith("piloto " + cli.CLI_TRY)
    assert "piloto run" not in cli.all_good_line(True, False)
    assert cli.all_good_line(True, True).endswith(cli.cli_try())


def test_brain_line_names_a_foreign_program_on_8765():
    """Lupa, 18 Dec: doctor said the brain was running while 8765 belonged to another program."""
    def open_(host, port):
        return port in (8765, 8766)

    owners = {8765: "/usr/bin/Python srv.py (pid 67082)", 8766: "/x/.venv/bin/python -m piloto.cli serve --port 8766 (pid 9)"}
    assert cli.brain_line(open_, owners.get) == "corriendo en 127.0.0.1:8766 (el 8765 lo usa otro programa)"
    line = cli.brain_line(lambda h, p: p == 8765, owners.get)
    assert line.startswith("no está corriendo. El puerto 8765 lo usa otro programa (Python srv.py, pid 67082)")
    assert cli.brain_line(lambda h, p: p == 8765, lambda p: "/v/bin/piloto serve (pid 3)") == "corriendo en 127.0.0.1:8765"
    assert "no pude confirmar" in cli.brain_line(lambda h, p: p == 8765, lambda p: None)
    assert cli.brain_line(lambda h, p: False, owners.get).startswith("no está corriendo (Piloto.app inicia uno")

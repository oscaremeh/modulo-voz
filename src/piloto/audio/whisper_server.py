"""Start whisper.cpp's `whisper-server` on this Mac when whisper-local needs it.

Speech-to-text "whisper-local" posts the audio to an OpenAI-compatible
Whisper server on loopback (audio/stt.py LocalWhisper). When nothing answers
there, `ensure_running` starts Homebrew's `whisper-server` (brew install
whisper-cpp) with a multilingual model (ggml-small, else ggml-base), bound to
the same loopback host and port, and waits until it accepts connections.
The server keeps running for the next utterances; its output goes to
whisper-server.log in the data folder.

When the program or a model is missing, the error says in Spanish how to
install it. PILOTO_WHISPER_AUTOSTART=0 turns the automatic start off.
"""

from __future__ import annotations

import os
import shlex
import socket
import subprocess
import threading
import time
from pathlib import Path
from urllib.parse import urlsplit

from .local_speech import LocalSpeechError

SERVER_NAME = "whisper-server"
# Multilingual models only (an ".en" model cannot hear Spanish), best first.
MODEL_NAMES = (
    "ggml-small.bin",
    "ggml-small-q8_0.bin",
    "ggml-small-q5_1.bin",
    "ggml-base.bin",
    "ggml-base-q8_0.bin",
    "ggml-base-q5_1.bin",
    "ggml-medium.bin",
    "ggml-large-v3-turbo.bin",
)
# whisper.cpp ships tiny test models (for-tests-ggml-*.bin, a few hundred KB):
# never a real model.
MIN_MODEL_BYTES = 10 * 1024 * 1024
MODEL_URL = "https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-small.bin"
START_WAIT_S = 30.0
# modelos/ at the repo root (src/piloto/audio/whisper_server.py -> root).
REPO_MODELS = Path(__file__).resolve().parents[3] / "modelos"

INSTALL_SHORT = "Instala whisper-cpp. Ver doctor."
MODEL_SHORT = "Falta modelo de Whisper. Ver doctor."
DOWN_SHORT = "Whisper local no arrancó."
INSTALL_HOWTO = (
    "Corre ./instalar.sh en la carpeta de Módulo Piloto (instala whisper-cpp y baja el modelo a modelos/), "
    "o a mano: brew install whisper-cpp y luego mkdir -p ~/.cache/whisper && "
    f"curl -L -o ~/.cache/whisper/ggml-small.bin {MODEL_URL}"
)
MODEL_HOWTO = (
    "Corre ./instalar.sh para bajar el modelo a modelos/, o descárgalo a mano: mkdir -p ~/.cache/whisper && "
    f"curl -L -o ~/.cache/whisper/ggml-small.bin {MODEL_URL} "
    "(o indica otro con PILOTO_WHISPER_MODEL=/ruta/al/modelo.bin)."
)

_LOCK = threading.Lock()
_STARTED: dict[str, subprocess.Popen] = {}


def autostart_enabled(env: dict[str, str] | None = None) -> bool:
    env = os.environ if env is None else env
    return (env.get("PILOTO_WHISPER_AUTOSTART") or "1").strip().lower() not in ("0", "false", "no", "off")


def _search_dirs(env: dict[str, str], home: Path) -> list[str]:
    dirs = [str(home / ".local/bin"), "/opt/homebrew/bin", "/usr/local/bin"]
    for entry in env.get("PATH", "").split(os.pathsep):
        if entry and os.path.isabs(entry) and entry not in dirs:
            dirs.append(entry)
    return dirs


def find_server(env: dict[str, str] | None = None, home: Path | None = None) -> str | None:
    """Absolute path to a trusted `whisper-server`, or None.
    PILOTO_WHISPER_SERVER_BIN names one explicitly (absolute path only)."""
    from ..providers.chatgpt import trusted_executable

    env = os.environ if env is None else env
    explicit = (env.get("PILOTO_WHISPER_SERVER_BIN") or "").strip()
    if explicit:
        p = os.path.expanduser(explicit)
        return trusted_executable(p) if os.path.isabs(p) else None
    for folder in _search_dirs(env, home or Path.home()):
        found = trusted_executable(os.path.join(folder, SERVER_NAME))
        if found:
            return found
    return None


def model_dirs(env: dict[str, str] | None = None, home: Path | None = None) -> list[Path]:
    env = os.environ if env is None else env
    home = home or Path.home()
    data = Path(env.get("PILOTO_DATA_DIR") or home / ".piloto").expanduser()
    return [
        REPO_MODELS,  # where ./instalar.sh puts the model and `make whisper` reads it
        data / "whisper",
        home / ".cache/whisper",
        home / ".cache/whisper.cpp",
        home / "Library/Application Support/whisper",
        Path("/opt/homebrew/share/whisper-cpp"),
        Path("/opt/homebrew/share/whisper.cpp"),
        Path("/usr/local/share/whisper-cpp"),
        Path("/usr/local/share/whisper.cpp"),
    ]


def _usable(path: Path) -> bool:
    try:
        return path.is_file() and path.stat().st_size >= MIN_MODEL_BYTES and ".en." not in path.name
    except OSError:
        return False


def find_model(env: dict[str, str] | None = None, home: Path | None = None) -> str | None:
    """A multilingual ggml model: PILOTO_WHISPER_MODEL, else the first of
    MODEL_NAMES (small before base) in the usual folders."""
    env = os.environ if env is None else env
    explicit = (env.get("PILOTO_WHISPER_MODEL") or "").strip()
    if explicit:
        p = Path(explicit).expanduser()
        return str(p) if p.is_file() else None
    dirs = model_dirs(env, home)
    for name in MODEL_NAMES:
        for d in dirs:
            if _usable(d / name):
                return str(d / name)
    return None


def _host_port_path(base_url: str) -> tuple[str, int, str]:
    u = urlsplit(base_url)
    host = u.hostname or "127.0.0.1"
    port = u.port or (443 if u.scheme == "https" else 80)
    return host, port, (u.path or "").rstrip("/")


def answers(host: str, port: int, timeout_s: float = 0.5) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout_s):
            return True
    except OSError:
        return False


def server_argv(server: str, model: str, base_url: str, language: str = "es", threads: int | None = None) -> list[str]:
    host, port, path = _host_port_path(base_url)
    threads = threads or max(2, min(8, (os.cpu_count() or 4) - 2))
    return [
        server,
        "--host",
        host,
        "--port",
        str(port),
        "--inference-path",
        f"{path}/audio/transcriptions",
        "-l",
        (language or "auto").split("-")[0].lower(),
        "-m",
        model,
        "-t",
        str(threads),
    ]


def start_command(base_url: str = "http://127.0.0.1:8178/v1", language: str = "es") -> str:
    """The command `ensure_running` would run, for doctor and the README."""
    server = find_server() or SERVER_NAME
    model = find_model() or "~/.cache/whisper/ggml-small.bin"
    return shlex.join(server_argv(server, model, base_url, language))


def _log_path(env: dict[str, str]) -> Path:
    data = Path(env.get("PILOTO_DATA_DIR") or Path.home() / ".piloto").expanduser()
    data.mkdir(mode=0o700, parents=True, exist_ok=True)
    return data / "whisper-server.log"


def ensure_running(
    base_url: str,
    language: str = "es",
    *,
    env: dict[str, str] | None = None,
    wait_s: float = START_WAIT_S,
    popen=subprocess.Popen,
) -> str:
    """Make sure a Whisper server answers at `base_url` (a loopback URL);
    start whisper-server when nothing does (the same command as `make whisper`). Returns "running" or "started".
    Raises LocalSpeechError (Spanish, short line plus detail) when it cannot."""
    env = os.environ if env is None else env
    host, port, _ = _host_port_path(base_url)
    where = f"{host}:{port}"
    with _LOCK:
        if answers(host, port):
            return "running"
        proc = _STARTED.get(where)
        if proc is None or proc.poll() is not None:
            server = find_server(env)
            if not server:
                raise LocalSpeechError(
                    INSTALL_SHORT,
                    f"No hay servidor Whisper local en {where} y no encuentro whisper-server. {INSTALL_HOWTO}",
                )
            model = find_model(env)
            if not model:
                raise LocalSpeechError(
                    MODEL_SHORT,
                    f"No hay servidor Whisper local en {where} y no encuentro un modelo de Whisper. {MODEL_HOWTO}",
                )
            log = _log_path(env)
            argv = server_argv(server, model, base_url, language)
            with open(log, "ab") as out:
                try:
                    proc = popen(
                        argv,
                        stdin=subprocess.DEVNULL,
                        stdout=out,
                        stderr=subprocess.STDOUT,
                        start_new_session=True,
                        close_fds=True,
                    )
                except OSError as exc:
                    raise LocalSpeechError(
                        DOWN_SHORT, f"No pude iniciar whisper-server ({exc.strerror or exc}). {INSTALL_HOWTO}"
                    ) from exc
            _STARTED[where] = proc
        deadline = time.monotonic() + wait_s
        while time.monotonic() < deadline:
            if answers(host, port):
                return "started"
            if proc.poll() is not None:
                break
            time.sleep(0.2)
        log = _log_path(env)
        raise LocalSpeechError(
            DOWN_SHORT,
            f"Inicié whisper-server pero no responde en {where}. Revisa {log}. {INSTALL_HOWTO}",
        )


def stop_started() -> None:
    """Stop the servers this process started (tests, shutdown)."""
    with _LOCK:
        for where, proc in list(_STARTED.items()):
            _STARTED.pop(where, None)
            if proc.poll() is None:
                proc.terminate()

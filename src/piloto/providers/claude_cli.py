"""Claude through the user's own `claude` CLI (Claude Code), with no API key.

Each planning turn runs one short `claude -p` process:

    claude -p --input-format stream-json --output-format stream-json --verbose
           --include-partial-messages --model <model> --tools ""
           --system-prompt <system> --no-session-persistence
           --strict-mcp-config --setting-sources ""

One JSON user message (text plus base64 screenshots) goes in on stdin, then
stdin is closed. The CLI answers with one JSON event per line; the text
deltas of its `stream_event` lines are yielded as they arrive, and the final
`result` event is the fallback when no delta came. Tools, MCP servers, user
settings and session files are all off: the CLI only writes text, and the
brain's parser and safety gate decide what each line does.

The child gets a trimmed environment without any API key (ANTHROPIC_API_KEY
and friends), so the CLI uses the user's signed-in Claude plan.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import os
from pathlib import Path
from typing import Any, AsyncIterator, Sequence

from .base import Frame, Message, ProviderError, StreamTiming, ToolSpec
from .chatgpt import _candidate_dirs, _path_dirs, _safe_owner, _SYSTEM_PATH, ownership_issue, trusted_executable

DEFAULT_MODEL = "haiku"
INSTALL_HINT = (
    "No encuentro el CLI `claude` (Claude Code). Instálalo con "
    "`curl -fsSL https://claude.ai/install.sh | bash` y luego ejecuta `claude` una vez para iniciar sesión."
)
SIGN_IN_HINT = "Abre Terminal, ejecuta `claude` y sigue los pasos para iniciar sesión con tu cuenta de Claude."

# Environment the CLI gets: what it needs to run, find its sign-in and reach
# the network. Never the brain's API keys: with ANTHROPIC_API_KEY set the CLI
# would bill that key instead of the user's Claude plan.
_ENV_KEEP = {
    "HOME",
    "USER",
    "LOGNAME",
    "SHELL",
    "TMPDIR",
    "LANG",
    "TERM",
    "CLAUDE_CONFIG_DIR",
    "SSL_CERT_FILE",
    "SSL_CERT_DIR",
    "NODE_EXTRA_CA_CERTS",
    "HTTPS_PROXY",
    "HTTP_PROXY",
    "NO_PROXY",
    "ALL_PROXY",
    "https_proxy",
    "http_proxy",
    "no_proxy",
    "all_proxy",
    "__CF_USER_TEXT_ENCODING",
}


def find_claude(config: Any = None, env: dict[str, str] | None = None, home: Path | None = None) -> str | None:
    """Absolute path to the user's `claude` CLI, or None. Looks only.

    An explicit PILOTO_CLAUDE_BIN must be an absolute path to a trusted
    executable, and nothing else is tried. Otherwise the usual install
    folders come first, then absolute PATH folders. Every candidate must pass
    `trusted_executable` (owned by root, an admin or this user)."""
    if ownership_issue():
        return None
    env = os.environ if env is None else env
    explicit = (getattr(config, "claude_bin", "") or env.get("PILOTO_CLAUDE_BIN") or "").strip()
    if explicit:
        p = os.path.expanduser(explicit)
        return trusted_executable(p) if os.path.isabs(p) else None
    seen: set[str] = set()
    home = home or Path.home()
    # ~/.claude/local: where Claude Code's older installer puts `claude`.
    # Kept in step with AgentCLI.ownDirectories in the app.
    for folder in [*_candidate_dirs(home), str(home / ".claude/local"), *_path_dirs(env)]:
        if folder in seen or not _safe_owner(Path(folder)):
            continue
        seen.add(folder)
        found = trusted_executable(os.path.join(folder, "claude"))
        if found:
            return found
    return None


def child_env(claude: str, env: dict[str, str] | None = None, home: Path | None = None) -> dict[str, str]:
    """A trimmed environment for the CLI: no API keys; PATH with trusted
    folders only (where `claude` was found, where it really lives, the usual
    install folders and the system ones)."""
    env = os.environ if env is None else env
    out = {k: v for k, v in env.items() if k in _ENV_KEEP or k.startswith("LC_")}
    folders = [
        os.path.dirname(claude),
        os.path.dirname(os.path.realpath(claude)),
        *_candidate_dirs(home or Path.home()),
        str((home or Path.home()) / ".claude/local"),
        *_SYSTEM_PATH,
    ]
    path: list[str] = []
    for f in folders:
        if f not in path and os.path.isdir(f) and _safe_owner(Path(f)):
            path.append(f)
    out["PATH"] = os.pathsep.join(path)
    return out


def build_input(messages: Sequence[Message], images: Sequence[Frame]) -> tuple[str, dict]:
    """(system prompt, the one stream-json user line). The conversation is
    flattened into one user message: `claude -p` takes no assistant turns."""
    system = "\n\n".join(m.content for m in messages if m.role == "system" and m.content)
    convo = [m for m in messages if m.role != "system" and m.content]
    if len(convo) == 1:
        text = convo[0].content
    else:
        text = "\n\n".join(f"[{m.role}]\n{m.content}" for m in convo)
    content: list[dict] = [
        {"type": "image", "source": {"type": "base64", "media_type": f.mime, "data": f.b64()}} for f in images
    ]
    content.append({"type": "text", "text": text or "Look at the screen and choose the next commands."})
    line = {"type": "user", "message": {"role": "user", "content": content}}
    return system, line


def launch_argv(claude: str, model: str, system: str) -> list[str]:
    argv = [
        claude,
        "-p",
        "--input-format",
        "stream-json",
        "--output-format",
        "stream-json",
        "--verbose",
        "--include-partial-messages",
        "--model",
        model or DEFAULT_MODEL,
        "--tools",
        "",
        "--no-session-persistence",
        "--strict-mcp-config",
        "--setting-sources",
        "",
    ]
    if system:
        argv += ["--system-prompt", system]
    return argv


def _short(text: str, limit: int = 300) -> str:
    text = " ".join(str(text or "").split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


def result_error(ev: dict) -> str:
    """A readable message for a failed `result` event."""
    detail = ev.get("result") or ev.get("error") or ev.get("subtype") or "error desconocido"
    if isinstance(detail, (dict, list)):
        detail = json.dumps(detail, ensure_ascii=False)
    msg = f"el CLI de Claude falló: {_short(str(detail))}"
    low = str(detail).lower()
    if any(w in low for w in ("login", "log in", "logged in", "authenticat", "oauth", "credential")):
        msg += f". {SIGN_IN_HINT}"
    return msg


class ClaudeCLIProvider:
    """Plans with the user's Claude plan through their own `claude` CLI."""

    supports_images = True
    supports_audio_in = False
    coordinate_space = "pixels"

    def __init__(
        self,
        model: str = "",
        *,
        claude_bin: str | None = None,
        workdir: str | None = None,
        turn_timeout_s: float = 90.0,
        env: dict[str, str] | None = None,
    ):
        self.model = "" if model in ("", "default") else model
        self.name = f"claude-cli:{self.model or DEFAULT_MODEL}"
        self.claude_bin = claude_bin
        self.workdir = workdir
        self.turn_timeout_s = turn_timeout_s
        self._env = env
        self.timing = StreamTiming()

    async def stream(
        self,
        messages: list[Message],
        *,
        images: Sequence[Frame] = (),
        tools: Sequence[ToolSpec] = (),
        max_tokens: int = 800,
    ) -> AsyncIterator[str]:
        self.timing = StreamTiming()
        if not self.claude_bin:
            raise ProviderError(ownership_issue() or INSTALL_HINT)
        system, line = build_input(messages, images)
        argv = launch_argv(self.claude_bin, self.model, system)
        cwd = None
        if self.workdir:
            Path(self.workdir).mkdir(mode=0o700, parents=True, exist_ok=True)
            cwd = self.workdir
        try:
            proc = await asyncio.create_subprocess_exec(
                *argv,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                cwd=cwd,
                env=child_env(self.claude_bin, self._env),
                limit=16 * 1024 * 1024,
            )
        except OSError as exc:
            raise ProviderError(f"no pude iniciar el CLI de Claude: {exc.strerror or exc}") from exc
        stderr_task = asyncio.ensure_future(proc.stderr.read()) if proc.stderr else None
        finished = False
        sent = False
        try:
            assert proc.stdin is not None and proc.stdout is not None
            try:
                proc.stdin.write((json.dumps(line, ensure_ascii=False) + "\n").encode("utf-8"))
                await proc.stdin.drain()
                proc.stdin.close()
            except (BrokenPipeError, ConnectionResetError):
                pass  # the CLI exited early; its stderr says why below
            deadline = asyncio.get_running_loop().time() + self.turn_timeout_s
            result_ev: dict | None = None
            while True:
                if deadline - asyncio.get_running_loop().time() <= 0:
                    raise TimeoutError
                async with asyncio.timeout_at(deadline):
                    raw = await proc.stdout.readline()
                if not raw:
                    break
                try:
                    ev = json.loads(raw)
                except ValueError:
                    continue
                if not isinstance(ev, dict):
                    continue
                kind = ev.get("type")
                if kind == "system":
                    self.timing.mark_headers()
                elif kind == "stream_event":
                    self.timing.mark_headers()
                    inner = ev.get("event") or {}
                    ikind = inner.get("type")
                    if ikind == "content_block_delta":
                        delta = inner.get("delta") or {}
                        text = delta.get("text") if delta.get("type") == "text_delta" else None
                        if isinstance(text, str) and text:
                            self.timing.mark_token()
                            sent = True
                            yield text
                    elif ikind == "message_start":
                        usage = (inner.get("message") or {}).get("usage") or {}
                        self.timing.input_tokens = usage.get("input_tokens", self.timing.input_tokens)
                    elif ikind == "message_delta":
                        usage = inner.get("usage") or {}
                        self.timing.output_tokens = usage.get("output_tokens", self.timing.output_tokens)
                        if (inner.get("delta") or {}).get("stop_reason") == "max_tokens":
                            self.timing.truncated = True
                elif kind == "result":
                    result_ev = ev
                    break
            if result_ev is None:
                rc = await _wait(proc, 5)
                err = (await _collect(stderr_task)).strip()
                finished = True
                detail = _short(err) if err else f"código de salida {rc}"
                raise ProviderError(f"el CLI de Claude terminó sin respuesta ({detail})")
            finished = True
            if result_ev.get("is_error") or result_ev.get("subtype") not in (None, "success"):
                raise ProviderError(result_error(result_ev))
            usage = result_ev.get("usage") or {}
            if self.timing.output_tokens is None:
                self.timing.output_tokens = usage.get("output_tokens")
            if result_ev.get("stop_reason") == "max_tokens":
                self.timing.truncated = True
            if not sent:
                text = result_ev.get("result")
                if isinstance(text, str) and text.strip():
                    self.timing.mark_token()
                    yield text
        except TimeoutError as exc:
            raise ProviderError(f"el CLI de Claude tardó más de {self.turn_timeout_s:.0f} s") from exc
        finally:
            if proc.returncode is None:
                with contextlib.suppress(ProcessLookupError):
                    proc.kill() if not finished else proc.terminate()
                with contextlib.suppress(Exception):
                    task = asyncio.ensure_future(proc.wait())
                    task.add_done_callback(lambda t: t.cancelled() or t.exception())
            if stderr_task is not None and not stderr_task.done():
                stderr_task.cancel()
            self.timing.mark_done()


async def _wait(proc: asyncio.subprocess.Process, timeout: float) -> int | None:
    try:
        async with asyncio.timeout(timeout):
            return await proc.wait()
    except TimeoutError:
        return None


async def _collect(task: asyncio.Future | None) -> str:
    if task is None:
        return ""
    try:
        async with asyncio.timeout(2):
            data = await task
    except (TimeoutError, asyncio.CancelledError, Exception):
        return ""
    return data.decode("utf-8", "replace") if isinstance(data, bytes) else ""


def create(model: str, config: Any) -> ClaudeCLIProvider:
    data_dir = Path(getattr(config, "data_dir", "") or Path.home() / ".piloto").expanduser()
    return ClaudeCLIProvider(
        model,
        claude_bin=find_claude(config),
        workdir=str(data_dir / "claude-cli-workdir"),
    )

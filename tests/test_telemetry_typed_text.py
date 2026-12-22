"""The run log keeps how long the typed text was, never the text."""

import asyncio
import json
from dataclasses import asdict

import pytest

from piloto.clock import ActionTiming, SessionClock
from piloto.telemetry import Telemetry, read_run
from piloto.typed_text import TypedTextScrubber, marker

SECRET = "Tr0ub4dor&3"


@pytest.fixture
def log(tmp_path):
    t = Telemetry(tmp_path / "runs", SessionClock())
    yield t
    t.close()


def stored(log) -> str:
    return "\n".join(json.dumps(e, ensure_ascii=False) for e in read_run(log.path))


@pytest.mark.parametrize(
    "line",
    [
        f'type "{SECRET}"',
        f"type '{SECRET}'",
        f"type {SECRET}",
        f'type: "{SECRET}"',
        f'type("{SECRET}")',
        f'TYPE "{SECRET}"',
        f'Type "{SECRET}"',
        f"type “{SECRET}”",
        f'write "{SECRET}"',
        f'- type "{SECRET}"',
        f'`type "{SECRET}"`',
        f'type #4 "{SECRET}"',
        f'type #4: "{SECRET}"',
        f'type "{SECRET}',  # cut at the token limit
    ],
)
@pytest.mark.parametrize("where", ["raw", "inside", "reply"])
def test_every_way_to_write_a_type_line_is_hidden(log, line, where):
    if where == "raw":
        log.event("rejected", raw=line, reason="x")
    elif where == "reply":
        log.event("turn_done", text=f"click 1 2\n{line}\npress enter\n")
    else:
        log.event("turn_done", text=line)
        log.event("turn", context=f"Confirmed commands: click 1 2 (ok); {line} (ok); press enter (ok)")
    text = stored(log)
    assert SECRET not in text and "[texto: 11 caracteres]" in text
    if where != "raw":
        assert "click 1 2" in text and "press enter" in text


def test_typed_text_that_comes_back_in_other_events_is_hidden(log):
    log.event("timing", **asdict(ActionTiming(1, 0, f'type #2 "{SECRET}"  [point 3]', extra={"error": f"no {SECRET}"})))
    log.event("turn", context=f'Elements:\n#2 textfield "Clave" value "{SECRET}"\nCursor at: 10 20')
    log.event("turn_done", text=f'say "ya puse {SECRET}"\n', prose=[f"I typed {SECRET}"])
    log.event("run_done", status="done", summary=f"escribí {SECRET}", error=None)
    assert SECRET not in stored(log)
    timing, turn, _, done = read_run(log.path)
    assert timing["command"] == "type #2 [texto: 11 caracteres]  [point 3]"
    assert timing["turn"] == 1 and timing["extra"] == {"error": "no [texto: 11 caracteres]"}
    assert "Cursor at: 10 20" in turn["context"]
    assert done["status"] == "done" and done["summary"] == "escribí [texto: 11 caracteres]" and done["error"] is None


@pytest.mark.parametrize("secret", ['a"b\\c d9', "it's \"mine\"", "C:\\", "uno\ndos clave", "ñandú 99", "x", "ab"])
def test_quotes_backslashes_and_short_texts(log, secret):
    from piloto.commands import parse_line, quote

    line = f"type {quote(secret)}"
    assert parse_line(line).args["text"] == secret
    log.event("rejected", raw=line, reason="r")
    log.event("turn", context=f"Feedback: rejected {line!r}: r | Confirmed commands: {line} (ok); click 5 6 (ok)")
    first, second = read_run(log.path)
    assert first["raw"] == f"type {marker(len(secret))}"
    assert second["context"].count(marker(len(secret))) == 2
    assert "click 5 6 (ok)" in second["context"] and quote(secret) not in second["context"]


def test_a_cut_quoted_line_does_not_expose_the_next_one():
    text = TypedTextScrubber().text(f"""last line 'type "abc' did not run | rejected 'type "{SECRET}"': no""")
    assert SECRET not in text and "abc" not in text


def test_a_password_spelled_key_by_key_is_hidden_and_shortcuts_stay(log):
    log.event("turn_done", text="press h\npress shift+Q\npress 7\npress enter\npress cmd+c\npress #7\n")
    assert read_run(log.path)[0]["text"].split("\n") == [
        "press [tecla]",
        "press shift+[tecla]",
        "press [tecla]",
        "press enter",
        "press cmd+c",
        "press #7",
        "",
    ]


def test_the_request_stays_with_recognizable_keys_hidden(log):
    log.event("task_start", task="abre Notas y usa sk-abcdefghij0123456789")
    (event,) = read_run(log.path)
    assert event["task"] == "abre Notas y usa [redacted]"


def test_ids_statuses_and_provider_errors_stay_readable(log):
    log.event("turn_done", text='type "done"\ntype "1000"\n')
    log.event("timing", command="click 1 2", extra={"cmd_id": "9f3c1a7be2d84c60a1b2c3d4e5f60718", "verdict": "allow"})
    log.event("run_done", status="done", summary="1000 listo", error='{"type": "invalid_request_error"}')
    _, timing, done = read_run(log.path)
    assert timing["extra"] == {"cmd_id": "9f3c1a7be2d84c60a1b2c3d4e5f60718", "verdict": "allow"}
    assert done["status"] == "done" and done["summary"] == "[texto: 4 caracteres] listo"
    assert done["error"] == '{"type": "invalid_request_error"}'


def test_a_long_context_is_not_cut(log):
    context = "\n".join(f'#{i} button "Fila {i}"' for i in range(8000))
    log.event("turn", context=context)
    assert read_run(log.path)[0]["context"] == context


def test_a_real_run_never_stores_what_it_typed(tmp_path):
    from test_brain import make

    brain, *_ = make([f'click 100 100\ntype "{SECRET}"\n', f'done "puse {SECRET}"\n'])
    brain.telemetry = Telemetry(tmp_path / "runs", brain.clock)
    asyncio.run(brain.run("pon mi clave"))
    brain.telemetry.close()
    text = brain.telemetry.path.read_text()
    assert "pon mi clave" in text and "[texto: 11 caracteres]" in text and SECRET not in text

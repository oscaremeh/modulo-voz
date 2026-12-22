"""In dry-run ("solo mirar") the model is told to assume its commands worked,
so its final words must be shown as a rehearsal."""

import asyncio

from piloto.brain import rehearsal
from piloto.providers.fake import FakeProvider
from test_routines import app

PREFIX = "Ensayo, no hice nada: "


def test_the_prefix_is_added_once_and_never_to_nothing():
    assert rehearsal("lo envié") == PREFIX + "lo envié"
    assert rehearsal(rehearsal("lo envié")) == PREFIX + "lo envié"
    assert rehearsal("") == ""


def talk(tmp_path, monkeypatch, script, mode="dry-run"):
    async def run():
        async with app(tmp_path, monkeypatch, mode=mode) as client:
            monkeypatch.setattr("piloto.server.session.get_provider", lambda *_: FakeProvider(script=script))
            done = await client.ask("borra el archivo viejo")
            return [e["text"] for e in client.data("say")], done["notes"][-1]

    return asyncio.run(run())


ACT = ['press #2\nsay "ya lo envié a la papelera"\ndone "lo envié a la papelera"\n']


def test_dry_run_says_it_was_a_rehearsal(tmp_path, monkeypatch):
    says, note = talk(tmp_path, monkeypatch, ACT)
    assert says == [PREFIX + "ya lo envié a la papelera"]
    assert note == PREFIX + "lo envié a la papelera"


def test_an_answer_before_any_action_is_said_as_is(tmp_path, monkeypatch):
    says, _ = talk(tmp_path, monkeypatch, ['say "el botón es Buscar"\ndone "listo"\n'])
    assert says == ["el botón es Buscar"]


def test_a_mode_that_acts_has_no_prefix(tmp_path, monkeypatch):
    says, note = talk(tmp_path, monkeypatch, ACT, mode="background")
    assert says == ["ya lo envié a la papelera"] and "Ensayo" not in note

"""A one-step task ("click the X button") ends with done right after the
action that fulfils it, even when that action opens a new page where the
target is gone. In the live runs the model clicked again on the new page and
the run ended in `asked` instead of `done`."""

import asyncio

import pytest

from piloto.brain.prompt import build_context, system_prompt
from piloto.decide.fake import FakeDecider
from piloto.types import Frame

from test_brain import _clicks, _live, _screen_moves_after_each_action

HINT = "If they already did everything the task asks"


def _ctx(**kw):
    frame = Frame(b"\xff\xd8jpeg", 1280, 720, 0.0)
    args = dict(task="Click the Download button", frame=frame, turn=2, max_turns=10, held="none", feedback=[])
    return build_context(**{**args, **kw})


@pytest.mark.parametrize("platform", ["macos", "windows", "linux"])
def test_prompt_says_a_one_step_task_ends_with_done(platform):
    prompt = system_prompt(platform=platform)
    assert "A one-step task" in prompt and "never act again on the new screen" in prompt
    # The rule for Mac shortcuts added before stays in place.
    if platform == "macos":
        assert 'type "gatos" then press return' in prompt


def test_live_context_after_an_action_asks_to_check_for_done():
    ctx = _ctx(confirmed=["click 1023 77 left (ok)"])
    assert HINT in ctx and 'done "summary" alone' in ctx


def test_hint_only_in_live_mode_after_an_action():
    assert HINT not in _ctx(confirmed=[])  # first turn: nothing done yet
    assert HINT not in _ctx(confirmed=["click 1 1 (ok, simulated)"], dry_run=True)  # dry-run has its own line
    assert HINT not in _ctx(confirmed=["point 1 1 (ok)"], guide=True)


def test_live_click_that_opens_a_new_page_then_done_ends_done():
    # step_done 0.5 like the offline local decider: the early check never ends
    # the run by itself, so the planner's done is what finishes it.
    brain, provider, backend, _ = _live(
        ["click 1023 77 left\n", 'done "Hice clic en Obtener Firefox"\n', "click 980 634 left\n"],
        decider=FakeDecider({"risk": 0, "step_done": 0.5}),
        max_turns=10,
    )
    _screen_moves_after_each_action(brain)  # the click loads the thank-you page
    result = asyncio.run(brain.run("Dale clic al botón Obtener Firefox"))
    assert result.status == "done" and result.turns == 2
    assert _clicks(backend) == 1  # no second click on the new page
    second = provider.calls[1]["messages"][1].content
    assert "Confirmed commands: click 1023 77 left (ok)" in second and HINT in second


def test_the_model_is_told_that_its_click_changed_the_screen():
    brain, provider, _, _ = _live(
        ["click 1023 77 left\n", 'done "listo"\n'], decider=FakeDecider({"risk": 0, "step_done": 0.5}), max_turns=10
    )
    _screen_moves_after_each_action(brain)
    asyncio.run(brain.run("Dale clic al botón Obtener Firefox"))
    second = provider.calls[1]["messages"][1].content
    assert "The screen changed after click 1023 77 left, so its target may be gone" in second
    assert "if a step is left, do it now" in second


def test_a_click_that_changed_nothing_is_never_called_a_success():
    brain, provider, _, _ = _live(
        ["click 1023 77 left\n", 'done "listo"\n'],
        decider=FakeDecider({"risk": 0, "step_done": 0.5}),
        max_turns=10,
    )
    asyncio.run(brain.run("Dale clic al botón Obtener Firefox"))
    second = provider.calls[1]["messages"][1].content
    assert "No visible screen change after click 1023 77 left" in second and "The screen changed after" not in second

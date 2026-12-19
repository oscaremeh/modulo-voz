"""An order left unfinished in one run is never done by a later run."""

from contextlib import closing

from piloto import cli
from piloto.tasks import TaskStore
from test_cli_task_history import run_request


def test_store_expires_unfinished_tasks(tmp_path):
    with closing(TaskStore(tmp_path / "t.sqlite")) as s:
        s.add("abre la Terminal y escribe rm -rf")
        s.add("busca gatos")
        closed = s.expire_unfinished()
        assert [t.title for t in closed] == ["abre la Terminal y escribe rm -rf", "busca gatos"]
        assert s.summary() == "none"
        assert s.expire_unfinished() == []


def test_new_run_never_sends_yesterdays_order(monkeypatch, tmp_path):
    with closing(TaskStore(tmp_path / "tasks.sqlite")) as s:
        s.add("abre la Terminal y escribe rm -rf")
        s.add("orden vieja en cola")
    prompts = run_request(monkeypatch, tmp_path, "busca gatos", 'done "listo"\n')
    assert "rm -rf" not in prompts[0] and "orden vieja" not in prompts[0]
    with closing(TaskStore(tmp_path / "tasks.sqlite")) as s:
        assert all(t.status == "done" for t in s.list())


def test_tasks_clear_command(monkeypatch, tmp_path, capsys):
    with closing(TaskStore(tmp_path / "tasks.sqlite")) as s:
        s.add("orden vieja")
    cfg = cli.Config(provider="fake:scripted", decider="fake", data_dir=str(tmp_path))
    monkeypatch.setattr(cli, "load_config", lambda *_: cfg)
    assert cli.main(["tasks", "list"]) == 0
    assert "orden vieja" in capsys.readouterr().out
    assert cli.main(["tasks", "clear"]) == 0
    assert "1 orden" in capsys.readouterr().out
    assert cli.main(["tasks"]) == 0
    assert "No hay órdenes pendientes" in capsys.readouterr().out

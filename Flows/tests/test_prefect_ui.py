from unittest.mock import MagicMock

import pytest

from flows.tools import prefect_ui


@pytest.fixture
def prefect(monkeypatch):
    """Replaces Prefect and the browser, and records what would have been started and run."""
    fake = MagicMock()
    fake.processes = {}

    def start(*arguments):
        process = fake.processes[arguments[0]] = MagicMock()
        process.poll.return_value = None
        return process

    fake.start.side_effect = start
    monkeypatch.setattr(prefect_ui, "start", fake.start)
    monkeypatch.setattr(prefect_ui, "run", fake.run)
    monkeypatch.setattr(prefect_ui, "answers", fake.answers)
    monkeypatch.setattr(prefect_ui.webbrowser, "open", fake.open)
    monkeypatch.setattr(prefect_ui.time, "sleep", fake.sleep)
    return fake


def test_starts_everything_the_first_time(prefect):
    # No server, then starting up, then healthy, and no work pool
    prefect.answers.side_effect = [False, False, True, False]
    prefect_ui.main()
    assert list(prefect.processes) == ["server", "worker"]
    assert [call.args[0] for call in prefect.run.call_args_list] == ["work-pool", "--no-prompt"]
    prefect.open.assert_called_once()


def test_running_server_is_used_and_left_running(prefect):
    prefect.answers.return_value = True
    prefect_ui.main()
    assert list(prefect.processes) == ["worker"]
    prefect.run.assert_called_once_with("--no-prompt", "deploy", "--all")


def test_server_is_stopped_if_deploying_fails(prefect):
    prefect.answers.side_effect = [False, True, True]
    prefect.run.side_effect = SystemExit("Failed")
    with pytest.raises(SystemExit):
        prefect_ui.main()
    prefect.processes["server"].terminate.assert_called_once()


def test_gives_up_if_the_server_does_not_start(prefect):
    prefect.answers.return_value = False
    server = MagicMock()
    server.poll.return_value = 1
    with pytest.raises(SystemExit, match="stopped"):
        prefect_ui.wait_for_server(server)

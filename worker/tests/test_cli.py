import json
import stat

import pytest

from aiplatform_worker import cli, config


@pytest.fixture
def config_path(tmp_path, monkeypatch):
    path = tmp_path / "worker.json"
    monkeypatch.setattr(config, "DEFAULT_PATH", path)
    return path


def test_pair_saves_token_privately(config_path, monkeypatch):
    sent = {}

    def fake_post(url, body):
        sent.update(url=url, body=body)
        return {"worker_id": "abc", "token": "secret-token"}

    monkeypatch.setattr(cli, "post_json", fake_post)

    assert cli.main(["pair", "K7MQ-2XPA", "--name", "laptop", "--server", "http://example.test/"]) == 0

    assert sent["url"] == "http://example.test/api/workers/pair/"
    assert sent["body"]["code"] == "K7MQ-2XPA"
    saved = json.loads(config_path.read_text())
    assert saved == {"server": "http://example.test", "worker_id": "abc", "token": "secret-token", "name": "laptop"}
    assert stat.S_IMODE(config_path.stat().st_mode) == 0o600


def test_pair_failure_saves_nothing(config_path, monkeypatch, capsys):
    def fake_post(url, body):
        raise cli.ApiError("This code is wrong, used or expired.")

    monkeypatch.setattr(cli, "post_json", fake_post)

    assert cli.main(["pair", "BAD"]) == 1
    assert not config_path.exists()
    assert "expired" in capsys.readouterr().err


def test_status_before_pairing(config_path, capsys):
    assert cli.main(["status"]) == 1
    assert "Not paired" in capsys.readouterr().out

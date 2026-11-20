import pytest

from swarm_squad import config


@pytest.fixture
def sentinel_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "SENTINEL_DIR", tmp_path / "sentinel")
    return config.SENTINEL_DIR

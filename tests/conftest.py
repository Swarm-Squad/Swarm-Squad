import numpy as np
import pytest

from swarm_squad import config, store
from swarm_squad.scripts.sentinel import dataset


class RuleLLM:
    """Stand-in supervisor: flags every UAV whose residual line reads above 3 m."""

    def chat(self, system, user, seed):
        flags = [
            int(line.split(":")[0].split()[1])
            for line in user.splitlines()
            if line.startswith("UAV")
            and float(line.split("residual mean ")[1].split()[0]) > 3
        ]
        return {
            "message": f"Watching UAV {flags}",
            "flags": flags,
            "confidence": 0.7,
            "action": "hold",
        }

    def embed(self, texts):
        return np.array([[len(t), t.count("UAV")] for t in texts], dtype="float32")


@pytest.fixture
def sentinel_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(dataset, "DIR", tmp_path / "sentinel")
    return dataset.DIR


@pytest.fixture
def rule_llm():
    return RuleLLM()


@pytest.fixture
def store_db(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "store.db")
    store.init()
    return config.DB_PATH

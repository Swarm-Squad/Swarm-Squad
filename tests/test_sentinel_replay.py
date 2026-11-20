import time

import numpy as np
import pytest

from swarm_squad import config, store
from swarm_squad.scripts.sentinel import dataset, replay


class RuleLLM:
    """Flags every UAV whose residual line reads above 3 m."""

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
        return np.zeros((len(texts), 2))


@pytest.fixture
def played(sentinel_dir, tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "store.db")
    dataset.generate("demo", 1, seed=3, spoof_prob=1, jam_prob=1, spoof_rate=(0.4, 0.5))
    dataset.supervise_all("demo", RuleLLM(), progress=lambda _: None)
    replay.play("demo", 0, speed=200)
    deadline = time.time() + 10
    while not replay.status()["done"] and time.time() < deadline:
        time.sleep(0.05)
    return dataset.episode("demo", 0)[0]


def test_replay_publishes_the_whole_episode(played):
    assert replay.status()["done"] and not replay.status()["playing"]
    mission = store.read("mission").iloc[0]
    assert (mission["episode"], mission["progress"], mission["playing"]) == (0, 1.0, 0)
    telemetry = store.read("telemetry")
    assert telemetry["vehicle"].tolist() == list(range(1, 11))
    assert set(telemetry["status"]) <= {"nominal", "jammed", "spoofed"}
    assert len(store.read("window")) == 10 * 30
    assert len(store.read("message")) == 3 * 30
    assert len(store.read("agent")) == 3 and len(store.read("system")) == 10


def test_replay_logs_fault_events(played):
    events = store.read("event")
    assert events["t"].is_monotonic_increasing
    spoofs = events[events["kind"] == "spoof"]
    assert spoofs["vehicle"].astype(int).tolist() == list(played["spoofed"])
    assert (events["kind"] == "jam").sum() == 1

import numpy as np
import pytest

from swarm_squad.scripts.sentinel import dataset
from swarm_squad.scripts.sentinel.features import windows
from swarm_squad.scripts.sentinel.sim import EpisodeConfig, simulate
from swarm_squad.scripts.sentinel.supervisor import Ollama, supervise


class FakeLLM:
    def __init__(self, reply=None):
        self.reply = reply or {
            "message": "UAV 2 looks off.",
            "flags": [99, 2, 2, 0],
            "confidence": 85,
            "action": "panic",
        }
        self.prompts = []

    def chat(self, system, user, seed):
        self.prompts.append((system, user))
        if "supervisor agent B" in system:
            raise ValueError("truncated JSON")
        return dict(self.reply)

    def embed(self, texts):
        return np.ones((len(texts), 4), dtype="float32")


@pytest.fixture(scope="module")
def episode_windows():
    _, ticks = simulate(EpisodeConfig(), 4)
    return windows(ticks.assign(episode=3))


def test_ollama_rejects_non_http_urls():
    with pytest.raises(ValueError, match="http or https"):
        Ollama("file:///etc/passwd", "llama")
    with pytest.raises(ValueError, match="http or https"):
        Ollama("localhost:11434", "llama")
    client = Ollama("http://localhost:11434", "llama")
    assert client.url == "http://localhost:11434"


def test_one_cleaned_verdict_per_agent_per_window(episode_windows):
    llm = FakeLLM()
    messages = supervise(episode_windows, llm)
    assert len(messages) == 30 * 3
    assert set(messages.columns) == {
        "episode", "window", "agent", "message", "flags", "confidence", "action", "ok", "emb",
    }  # fmt: skip
    a = messages[messages["agent"] == 0].iloc[0]
    assert (a["episode"], a["flags"], a["confidence"], a["action"]) == (
        3,
        [2],
        0.85,
        "hold",
    )
    b = messages[messages["agent"] == 1].iloc[0]
    assert not b["ok"] and b["flags"] == []


def test_agents_see_the_previous_window(episode_windows):
    llm = FakeLLM()
    supervise(episode_windows, llm)
    first, later = llm.prompts[0][1], llm.prompts[3][1]
    assert "No messages yet." in first
    assert 'Agent C (flags [2], confidence 0.85): "UAV 2 looks off."' in later
    assert "You (flags" in later
    assert "UAV 1:" in first and "UAV 5:" not in first


def test_supervise_all_skips_finished_episodes(sentinel_dir):
    dataset.generate("tiny", 2, seed=1)
    dataset.supervise_all("tiny", FakeLLM(), workers=2, progress=lambda _: None)

    class Unreachable(FakeLLM):
        def chat(self, *a, **k):
            raise AssertionError("already supervised")

    dataset.supervise_all("tiny", Unreachable(), progress=lambda _: None)
    _, w = dataset.load("tiny")
    assert w["n_agree"].notna().all()
    assert (
        len(list((sentinel_dir / "data" / "tiny" / "messages").glob("*.parquet"))) == 2
    )

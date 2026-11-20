import numpy as np
import pandas as pd
import pytest

from swarm_squad.scripts.sentinel.features import (
    LANGUAGE,
    NUMERIC,
    emb_columns,
    windows,
)
from swarm_squad.scripts.sentinel.sim import (
    JAMMED,
    NOMINAL,
    SPOOFED,
    TRUTH,
    EpisodeConfig,
    simulate,
)


@pytest.fixture(scope="module")
def ticks():
    _, ticks = simulate(EpisodeConfig(spoof_prob=0, jam_prob=0), 3)
    return ticks.assign(episode=5)


def test_one_row_per_vehicle_window(ticks):
    w = windows(ticks)
    assert len(w) == 10 * 30
    assert set(NUMERIC) <= set(w.columns)
    assert w[NUMERIC].notna().all().all()
    assert (w["episode"] == 5).all()


def test_window_label_is_majority_with_ties_to_the_severe_status(ticks):
    ticks = ticks.copy()
    v1 = ticks["vehicle"] == 1
    ticks.loc[v1 & (ticks["t"] < 1.05), "status"] = JAMMED  # 11 of window 0's 20 ticks
    ticks.loc[v1 & ticks["t"].between(2.0, 2.95), "status"] = (
        SPOOFED  # 10 of window 1's 20 ticks
    )
    w = windows(ticks).set_index(["vehicle", "window"])
    assert w.loc[(1, 0), "status3"] == JAMMED
    assert w.loc[(1, 1), "status3"] == SPOOFED
    assert w.loc[(1, 2), "status3"] == NOMINAL
    assert w.loc[(1, 1), "compromised"] == 1


def test_language_features_from_messages(ticks):
    messages = pd.DataFrame(
        {
            "episode": [5, 5, 5],
            "window": [4, 4, 4],
            "agent": [0, 1, 2],
            "message": [
                "UAV 3 drifts from its ranges.",
                "Agree on uav3, also watching UAV-7.",
                "All nominal.",
            ],
            "flags": [[3], [3, 7], []],
            "confidence": [0.6, 0.9, 0.2],
            "emb": [np.ones(4), np.zeros(4), np.full(4, 5.0)],
        }
    )
    w = windows(ticks, messages).set_index(["window", "vehicle"])
    assert w.loc[(4, 3), ["flag_any", "n_agree", "conf", "n_mentions"]].tolist() == [
        1,
        2,
        0.9,
        2,
    ]
    assert w.loc[(4, 7), ["n_agree", "n_mentions"]].tolist() == [1, 1]
    assert w.loc[(4, 1), ["flag_any", "n_agree", "conf", "n_mentions"]].tolist() == [
        0,
        0,
        0,
        0,
    ]
    assert w.loc[(4, 3), emb_columns(w)].tolist() == [0.5] * 4
    assert w.loc[(5, 3), LANGUAGE].tolist() == [0, 0, 0, 0]


def test_unsupervised_episodes_have_no_language_features(ticks):
    other = ticks.assign(episode=6)
    messages = pd.DataFrame(
        {
            "episode": [5],
            "window": [0],
            "agent": [0],
            "message": ["UAV 1"],
            "flags": [[1]],
            "confidence": [0.5],
        }
    )
    w = windows(pd.concat([ticks, other]), messages)
    assert w.loc[w["episode"] == 6, LANGUAGE].isna().all().all()
    assert w.loc[w["episode"] == 5, LANGUAGE].notna().all().all()


def test_features_never_use_truth():
    assert not set(TRUTH) & set(NUMERIC + LANGUAGE)

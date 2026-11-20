import pandas as pd

from swarm_squad.scripts.sentinel.sim import (
    JAMMED,
    NOMINAL,
    SPOOFED,
    EpisodeConfig,
    simulate,
)


def test_same_seed_same_episode():
    a = simulate(EpisodeConfig(), 7)
    b = simulate(EpisodeConfig(), 7)
    assert a[0] == b[0]
    pd.testing.assert_frame_equal(a[1], b[1])


def test_fault_free_episode_is_all_nominal():
    meta, ticks = simulate(EpisodeConfig(spoof_prob=0, jam_prob=0), 1)
    assert meta["spoofed"] == [] and not meta["jam"]
    assert (ticks["status"] == NOMINAL).all()
    assert len(ticks) == 600 * 10


def test_spoofed_vehicles_disagree_with_ranging():
    meta, ticks = simulate(
        EpisodeConfig(spoof_prob=1, jam_prob=0, spoof_rate=(0.4, 0.5)), 2
    )
    late = ticks[ticks["t"] > max(meta["spoof_onset"]) + 10]
    spoofed = late["status"] == SPOOFED
    assert spoofed.any()
    assert (
        late.loc[spoofed, "res_mean"].mean() > 2 * late.loc[~spoofed, "res_mean"].mean()
    )


def test_jamming_drops_packet_delivery():
    for seed in range(50):
        _, ticks = simulate(EpisodeConfig(spoof_prob=0, jam_prob=1), seed)
        if (ticks["status"] == JAMMED).sum() > 100:
            break
    pdr = ticks["n_rx"] / ticks["n_exp"].clip(lower=1)
    assert (
        pdr[ticks["status"] == JAMMED].mean()
        < pdr[ticks["status"] == NOMINAL].mean() - 0.3
    )

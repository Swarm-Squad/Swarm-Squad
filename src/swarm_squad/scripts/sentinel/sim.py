"""
Sentinel episode simulator: a UAV formation flying a campus loop while some
vehicles are GNSS-spoofed or fly through a jamming zone.

Pure computation, no I/O. Positions are local ENU metres around `config.ORIGIN`.
`TRUTH` columns are ground truth for labels and display only; every other tick
column is something the swarm itself could observe.
"""

from dataclasses import dataclass

import numpy as np
import pandas as pd

NOMINAL, JAMMED, SPOOFED = 0, 1, 2
STATUS = ("nominal", "jammed", "spoofed")
TRUTH = ["x", "y", "z", "vx", "vy", "vz", "status"]
OBSERVED = [
    "gx", "gy", "gz", "gvx", "gvy", "gvz",
    "form_err", "u", "n_rx", "n_exp", "latency", "rssi", "res_mean", "res_max",
]  # fmt: skip
N_AGENTS = 3
JAM_KEYS = ("x", "y", "radius", "onset", "intensity")

LOOP = (220.0, 150.0)  # mission ellipse semi-axes (m)
ALTITUDE = 50.0
SPEED = 6.0
SPACING = 15.0
RADIO_RANGE = 40.0
KP, KD, KC = 0.4, 1.2, 0.3
U_MAX, V_MAX = 4.0, 12.0
GNSS_TAU = 5.0
WIND_TAU = 2.0
# Packet reception exp(-beta (r/r0)^v): the link model of scripts/formation.py
BETA, R0, NU = 2e-4, 5.0, 3.0


@dataclass(frozen=True)
class EpisodeConfig:
    n_vehicles: int = 10
    duration: float = 60.0
    dt: float = 0.1
    spoof_prob: float = 0.5
    spoof_rate: tuple[float, float] = (0.05, 0.5)  # GNSS drift speed (m/s)
    jam_prob: float = 0.5


def reference(t, theta0, direction):
    """Mission reference position and velocity on the loop at times `t`."""
    a, b = LOOP
    w = direction * SPEED * np.sqrt(2) / np.hypot(a, b)
    th = theta0 + w * np.asarray(t, float)
    pos = np.stack([a * np.cos(th), b * np.sin(th), np.full_like(th, ALTITUDE)], -1)
    vel = np.stack([-a * w * np.sin(th), b * w * np.cos(th), np.zeros_like(th)], -1)
    return pos, vel


def slots(n):
    """Formation offsets: a near-square grid with alternating altitude."""
    cols = int(np.ceil(np.sqrt(n)))
    i = np.arange(n)
    off = np.stack([i % cols, i // cols, i % 2], 1).astype(float)
    off[:, :2] = (off[:, :2] - off[:, :2].mean(0)) * SPACING
    off[:, 2] = (off[:, 2] - 0.5) * 4.0
    return off


def clusters(n):
    """Supervising agent of each vehicle: contiguous slot blocks, one per agent."""
    blocks = np.array_split(np.arange(n), N_AGENTS)
    return np.concatenate([np.full(len(b), k) for k, b in enumerate(blocks)])


def simulate(cfg: EpisodeConfig, seed: int):
    """Fly one episode: (meta, ticks) = the drawn faults, one row per vehicle per step."""
    rng = np.random.default_rng(seed)
    n, dt = cfg.n_vehicles, cfg.dt
    t = np.arange(int(round(cfg.duration / dt))) * dt
    theta0, direction = rng.uniform(0, 2 * np.pi), int(rng.choice([-1, 1]))
    ref_p, ref_v = reference(t, theta0, direction)
    off = slots(n)
    gnss_sigma, wind_sigma = rng.uniform(0.3, 1.0), rng.uniform(0.05, 0.4)
    spoof_onset, spoof_drift, jam = _faults(cfg, rng, theta0, direction)

    axis = np.array([1.0, 1.0, 1.5])  # GNSS is worse vertically
    phi = np.exp(-dt / GNSS_TAU)
    gnss_step = np.sqrt(1 - phi**2) * gnss_sigma * axis
    gust_step = wind_sigma * np.sqrt(2 * dt / WIND_TAU)
    eye = np.eye(n, dtype=bool)
    p = ref_p[0] + off + rng.normal(0, 1, (n, 3))
    v = np.repeat(ref_v[:1], n, 0)
    err = rng.normal(0, gnss_sigma, (n, 3)) * axis
    wind = np.zeros((n, 3))
    heard = np.full((n, n), -np.inf)  # [receiver, sender] time of the last packet
    nbr_p, nbr_v = np.zeros((n, n, 3)), np.zeros((n, n, 3))
    out = {k: np.empty((len(t), n)) for k in TRUTH + OBSERVED}

    for s, now in enumerate(t):
        jam_level = np.zeros(n)
        if jam and now >= jam["onset"]:
            inside = np.hypot(p[:, 0] - jam["x"], p[:, 1] - jam["y"]) <= jam["radius"]
            jam_level = np.where(inside, jam["intensity"], 0.0)

        # GNSS: correlated error, jamming jitter, spoofed drift.
        # Doppler velocity is not spoofed.
        err = phi * err + gnss_step * rng.normal(size=(n, 3))
        drift = np.clip(now - spoof_onset, 0, None)[:, None] * spoof_drift
        jitter = (3 * gnss_sigma * jam_level)[:, None] * axis * rng.normal(size=(n, 3))
        p_hat = p + err + drift + jitter
        v_hat = v + (0.1 + 0.5 * jam_level)[:, None] * rng.normal(size=(n, 3))

        # Radio degraded by jamming at both ends; UWB ranging is independent of GNSS
        d = np.linalg.norm(p[:, None] - p[None], axis=-1)
        in_range = (d <= RADIO_RANGE) & ~eye
        p_rx = (
            np.exp(-BETA * (d / R0) ** NU)
            * (1 - jam_level)[:, None]
            * (1 - 0.5 * jam_level)
        )
        rx = in_range & (rng.random((n, n)) < p_rx)
        heard[rx] = now
        nbr_p[rx] = np.broadcast_to(p_hat, (n, n, 3))[rx]
        nbr_v[rx] = np.broadcast_to(v_hat, (n, n, 3))[rx]
        latency = (
            8
            + rng.exponential(4, (n, n))
            + 60 * jam_level[:, None] * rng.exponential(1, (n, n))
        )
        rssi = (
            -40 - 22 * np.log10(np.maximum(d, 1)) + 8 * jam_level[:, None]
            + (2 + 10 * jam_level)[:, None] * rng.normal(size=(n, n))
        )  # fmt: skip
        uwb = d + rng.normal(0, 0.1, (n, n))
        resid = np.abs(np.linalg.norm(p_hat[:, None] - p_hat[None], axis=-1) - uwb)

        # Consensus control on reported positions; neighbours are dead-reckoned
        # from their last packet
        fresh = (now - heard) <= 1.0
        age = np.where(fresh, now - heard, 0.0)[..., None]
        rel = nbr_p + nbr_v * age - p_hat[:, None] - (off[None] - off[:, None])
        cons = (
            np.where(fresh[..., None], rel, 0).sum(1)
            / np.maximum(fresh.sum(1), 1)[:, None]
        )
        target = ref_p[s] + off
        u = KP * (target - p_hat) + KD * (ref_v[s] - v_hat) + KC * cons
        u *= _limit(u, U_MAX)

        status = np.where(
            now >= spoof_onset, SPOOFED, np.where(jam_level > 0, JAMMED, NOMINAL)
        )
        row = dict(
            x=p[:, 0], y=p[:, 1], z=p[:, 2], status=status,
            vx=v[:, 0], vy=v[:, 1], vz=v[:, 2],
            gx=p_hat[:, 0], gy=p_hat[:, 1], gz=p_hat[:, 2],
            gvx=v_hat[:, 0], gvy=v_hat[:, 1], gvz=v_hat[:, 2],
            form_err=np.linalg.norm(p_hat - target, axis=1),
            u=np.linalg.norm(u, axis=1),
            n_rx=rx.sum(1), n_exp=in_range.sum(1),
            latency=_row_mean(latency, rx), rssi=_row_mean(rssi, rx),
            res_mean=_row_mean(resid, rx), res_max=_row_max(resid, rx),
        )  # fmt: skip
        for k, val in row.items():
            out[k][s] = val

        wind += -wind * dt / WIND_TAU + gust_step * rng.normal(size=(n, 3))
        v = v + (u + wind) * dt
        v *= _limit(v, V_MAX)
        p = p + v * dt

    ticks = pd.DataFrame(
        {
            "t": np.repeat(t, n).round(3),
            "vehicle": np.tile(np.arange(1, n + 1), len(t)).astype("int16"),
            "cluster": np.tile(clusters(n), len(t)).astype("int8"),
            **{k: a.reshape(-1).astype("float32") for k, a in out.items()},
        }
    )
    ticks = ticks.astype({"status": "int8", "n_rx": "int16", "n_exp": "int16"})

    spoofed = np.flatnonzero(np.isfinite(spoof_onset))
    meta = dict(
        seed=int(seed), n_vehicles=n, duration=cfg.duration, dt=dt,
        theta0=float(theta0), direction=direction,
        gnss_sigma=float(gnss_sigma), wind_sigma=float(wind_sigma),
        spoofed=(spoofed + 1).tolist(),
        spoof_onset=spoof_onset[spoofed].tolist(),
        spoof_rate=np.linalg.norm(spoof_drift[spoofed], axis=1).tolist(),
        jam=jam is not None,
        **{f"jam_{k}": float((jam or {}).get(k, np.nan)) for k in JAM_KEYS},
    )  # fmt: skip
    return meta, ticks


def _faults(cfg, rng, theta0, direction):
    n = cfg.n_vehicles
    onset, drift = np.full(n, np.inf), np.zeros((n, 3))
    if rng.random() < cfg.spoof_prob:
        ids = rng.choice(n, rng.integers(1, 3), replace=False)
        onset[ids] = rng.uniform(10, 40, len(ids))
        heading = rng.uniform(0, 2 * np.pi, len(ids))
        rate = rng.uniform(*cfg.spoof_rate, len(ids))
        drift[ids, 0], drift[ids, 1] = rate * np.cos(heading), rate * np.sin(heading)

    jam = None
    if rng.random() < cfg.jam_prob:
        start = rng.uniform(0, 30)
        crossing = rng.uniform(start + 5, cfg.duration - 5)
        center = reference(crossing, theta0, direction)[0][:2] + rng.normal(0, 15, 2)
        jam = dict(
            x=center[0], y=center[1], radius=rng.uniform(30, 70),
            onset=start, intensity=rng.uniform(0.5, 0.95),
        )  # fmt: skip
    return onset, drift, jam


def _limit(vec, cap):
    return np.minimum(1, cap / np.maximum(np.linalg.norm(vec, axis=1), 1e-9))[:, None]


def _row_mean(x, mask):
    count = mask.sum(1)
    return np.where(
        count > 0, np.where(mask, x, 0).sum(1) / np.maximum(count, 1), np.nan
    )


def _row_max(x, mask):
    return np.where(mask.any(1), np.where(mask, x, -np.inf).max(1), np.nan)

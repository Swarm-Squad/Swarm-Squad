"""
Per-vehicle, per-window feature table for the sentinel classifiers.

Numeric features use only observed tick columns. Language features summarise
the supervisors' messages for that window and are NaN for episodes that were
never supervised.
"""

import re
import warnings

import numpy as np
import pandas as pd

from swarm_squad.scripts.sentinel.sim import JAMMED, NOMINAL, SPOOFED

KEY = ["episode", "window", "vehicle"]
NUMERIC = [
    "res_mean", "res_max", "form_err", "vel_innov", "gnss_jitter",
    "pdr", "n_nbrs", "latency", "rssi_mean", "rssi_var", "effort",
]  # fmt: skip
LANGUAGE = ["flag_any", "n_agree", "conf", "n_mentions"]
LABELS = {
    "res_mean": "GNSS/range residual, mean (m)",
    "res_max": "GNSS/range residual, max (m)",
    "form_err": "Formation error (m)",
    "vel_innov": "Velocity mismatch (m/s)",
    "gnss_jitter": "GNSS jitter (m)",
    "pdr": "Packet delivery ratio",
    "n_nbrs": "Neighbours heard",
    "latency": "Latency (ms)",
    "rssi_mean": "RSSI mean (dBm)",
    "rssi_var": "RSSI variance (dB²)",
    "effort": "Control effort (m/s²)",
    "flag_any": "Flagged by any agent",
    "n_agree": "Agents agreeing",
    "conf": "Agent confidence",
    "n_mentions": "Messages mentioning the UAV",
}
EMB = "emb_"
# A vehicle that heard nobody: timeout latency, noise-floor RSSI, no residual evidence
NO_LINK = {
    "latency": 1000.0,
    "rssi_mean": -100.0,
    "rssi_var": 0.0,
    "res_mean": 0.0,
    "res_max": 0.0,
}
MENTION = re.compile(r"\b(?:uav|vehicle|drone)s?[\s#-]*(\d+)", re.I)


def windows(ticks, messages=None, width=2.0):
    """One row per (episode, window, vehicle): features plus `status3`, `compromised`."""
    if "episode" not in ticks:
        ticks = ticks.assign(episode=0)
    out = pd.concat(
        [_numeric(ep, width) for _, ep in ticks.groupby("episode")], ignore_index=True
    )
    if messages is not None and len(messages):
        out = _language(out, messages)
    return out


def emb_columns(df):
    return [c for c in df.columns if c.startswith(EMB)]


def mentions(text):
    """Vehicle ids a message refers to, e.g. 'UAV 3' or 'drone #12'."""
    return sorted({int(m) for m in MENTION.findall(text)})


def _numeric(ep, width):
    ep = ep.sort_values(["vehicle", "t"])
    vehicles = ep["vehicle"].unique()
    n = len(vehicles)
    steps = len(ep) // n
    tt = ep["t"].to_numpy()[:2]
    dt = float(tt[1] - tt[0])
    per = int(round(width / dt))
    nw = steps // per

    def col(name):
        return (
            ep[name]
            .to_numpy(float)
            .reshape(n, steps)[:, : nw * per]
            .reshape(n, nw, per)
        )

    g = np.stack([col(c) for c in ("gx", "gy", "gz")], -1)
    gv = np.stack([col(c) for c in ("gvx", "gvy", "gvz")], -1)
    implied = (g[:, :, -1] - g[:, :, 0]) / ((per - 1) * dt)
    accel = g[:, :, 2:] - 2 * g[:, :, 1:-1] + g[:, :, :-2]
    rssi = col("rssi")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        feats = dict(
            res_mean=np.nanmean(col("res_mean"), 2),
            res_max=np.nanmax(col("res_max"), 2),
            form_err=col("form_err").mean(2),
            vel_innov=np.linalg.norm(gv.mean(2) - implied, axis=-1),
            gnss_jitter=np.sqrt((np.linalg.norm(accel, axis=-1) ** 2).mean(2)),
            pdr=col("n_rx").sum(2) / np.maximum(col("n_exp").sum(2), 1),
            n_nbrs=col("n_rx").mean(2),
            latency=np.nanmean(col("latency"), 2),
            rssi_mean=np.nanmean(rssi, 2),
            rssi_var=np.nanvar(rssi, 2),
            effort=col("u").mean(2),
        )
    status = col("status")
    # Majority status over the window's ticks; ties go to the more severe status
    frac = np.stack([(status == k).mean(2) for k in (SPOOFED, JAMMED, NOMINAL)])
    status3 = SPOOFED - frac.argmax(0)

    cluster = ep.groupby("vehicle")["cluster"].first().loc[vehicles].to_numpy()
    df = pd.DataFrame(
        {
            "episode": ep["episode"].iloc[0],
            "window": np.tile(np.arange(nw), n),
            "vehicle": np.repeat(vehicles, nw),
            "cluster": np.repeat(cluster, nw),
            "t_end": np.tile((np.arange(nw) + 1) * width, n),
            **{k: v.reshape(-1) for k, v in feats.items()},
            "status3": status3.reshape(-1),
        }
    ).fillna(NO_LINK)
    df["compromised"] = (df["status3"] != NOMINAL).astype(int)
    return df.sort_values(KEY, ignore_index=True)


def _language(base, messages):
    rows = base[KEY]
    flags = (
        messages[["episode", "window", "agent", "flags", "confidence"]]
        .explode("flags")
        .dropna(subset=["flags"])
    )
    flags["vehicle"] = flags["flags"].astype(int)
    agree = flags.groupby(KEY).agg(
        n_agree=("agent", "nunique"), conf=("confidence", "max")
    )

    cited = messages.assign(vehicle=messages["message"].map(mentions)).explode(
        "vehicle", ignore_index=True
    )
    cited = cited.dropna(subset=["vehicle"]).astype({"vehicle": int})
    lang = rows.merge(agree, on=KEY, how="left").merge(
        cited.groupby(KEY).size().rename("n_mentions"), on=KEY, how="left"
    )
    if "emb" in cited and len(cited):
        emb = np.stack(cited["emb"].to_numpy()).astype("float32")
        emb = pd.DataFrame(
            emb, columns=[f"{EMB}{i}" for i in range(emb.shape[1])], index=cited.index
        )
        lang = lang.merge(emb.join(cited[KEY]).groupby(KEY).mean(), on=KEY, how="left")

    supervised = lang["episode"].isin(messages["episode"].unique())
    filled = [c for c in lang.columns if c not in KEY]
    lang.loc[supervised, filled] = lang.loc[supervised, filled].fillna(0)
    lang.insert(3, "flag_any", (lang["n_agree"] > 0).astype(float).where(supervised))
    return base.merge(lang, on=KEY, how="left")

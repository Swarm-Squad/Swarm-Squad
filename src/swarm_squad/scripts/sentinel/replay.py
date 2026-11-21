"""
Play a sentinel episode into the store in scaled real time, so the map, chat,
log and plot pages can follow it.
"""

import json
import threading
import time

import numpy as np
import pandas as pd

from swarm_squad import config, store
from swarm_squad.scripts.sentinel import dataset
from swarm_squad.scripts.sentinel.features import EMB, windows
from swarm_squad.scripts.sentinel.sim import JAMMED, LOOP, STATUS, clusters
from swarm_squad.scripts.sentinel.supervisor import NAMES

FRAME_SECONDS = 0.1  # wall-clock period between published frames
WIDTH = 2.0  # window length (s), as used by the supervisors
G = 9.81

_lock = threading.Lock()
_player = None


def play(name, eid, speed=1.0):
    """Play episode `eid` of dataset `name`; resumes (at the new speed) if it is already loaded."""
    global _player
    with _lock:
        if _player and _player.key == (name, eid) and _player.is_alive():
            _player.speed = speed
            _player.running.set()
            return
        if _player:
            _player.stopped.set()
        _player = _Player(name, eid, speed)
        _player.start()


def pause():
    if _player:
        _player.running.clear()
        store.write("mission", [_player.ep.mission(_player.t, False, _player.speed)])


def status():
    """Where the loaded episode is: {dataset, episode, t, duration, speed, playing, done}."""
    if not _player:
        return {}
    p = _player
    return dict(
        dataset=p.key[0],
        episode=p.key[1],
        t=p.t,
        duration=p.ep.duration,
        speed=p.speed,
        playing=p.running.is_set() and p.is_alive(),
        done=not p.is_alive(),
    )


def to_lonlat(x, y):
    """Local ENU metres to (lon, lat) around the map origin."""
    lon0, lat0 = config.ORIGIN
    x, y = np.asarray(x, float), np.asarray(y, float)
    return lon0 + x / (111_320 * np.cos(np.radians(lat0))), lat0 + y / 110_540


class _Player(threading.Thread):
    def __init__(self, name, eid, speed):
        super().__init__(name="sentinel-replay", daemon=True)
        self.key, self.speed, self.t = (name, eid), speed, 0.0
        self.running, self.stopped = threading.Event(), threading.Event()
        self.running.set()
        self.ep = _Episode(name, eid, *dataset.episode(name, eid))

    def run(self):
        ep = self.ep
        store.reset()
        clock, shown, published = 0.0, -1, None
        while not self.stopped.is_set():
            playing = self.running.wait(timeout=0.2)
            k = min(int(round(clock / ep.dt)), ep.steps - 1)
            if k != shown or playing != published:
                self.t = k * ep.dt
                ep.publish(k, self.t, playing, self.speed)
                shown, published = k, playing
            if not playing:
                continue
            if k == ep.steps - 1:
                break
            time.sleep(FRAME_SECONDS)
            clock += FRAME_SECONDS * self.speed
        self.running.clear()
        if not self.stopped.is_set():
            self.t = ep.duration
            store.write("mission", [ep.mission(self.t, False, self.speed)])


class _Episode:
    """Everything one replay publishes, precomputed per tick, per window and per event."""

    def __init__(self, name, eid, meta, ticks, messages):
        self.name, self.eid, self.meta = name, eid, meta
        self.n, self.dt, self.duration = (
            int(meta["n_vehicles"]),
            float(meta["dt"]),
            float(meta["duration"]),
        )
        ticks = ticks.sort_values(["t", "vehicle"], ignore_index=True)
        self.steps = len(ticks) // self.n
        self.per = int(round(WIDTH / self.dt))
        self.messages = messages
        win = windows(ticks, messages)

        self.telemetry = self._telemetry(ticks)
        self.logs = {
            "metric": self._windows(win),
            "message": self._messages(),
            "event": self._events(ticks),
        }
        self.sent = dict.fromkeys(self.logs, 0)
        self.route = json.dumps(_route())

    def publish(self, k, t, playing, speed):
        for table, rows in self.logs.items():
            fresh = rows.iloc[
                self.sent[table] : rows["t"].searchsorted(t + 1e-6, side="right")
            ]
            if len(fresh):
                store.write(table, fresh)
                self.sent[table] += len(fresh)
                if table == "metric":
                    store.write(
                        "system",
                        _system(fresh[fresh["window"] == fresh["window"].max()]),
                    )
                elif table == "message":
                    store.write(
                        "agent",
                        self._agents(fresh[fresh["window"] == fresh["window"].max()]),
                    )
        store.write("telemetry", self.telemetry.iloc[k * self.n : (k + 1) * self.n])
        store.write("mission", [self.mission(t, playing, speed)])

    def mission(self, t, playing, speed):
        m = self.meta
        jam_lon, jam_lat = (
            to_lonlat(m["jam_x"], m["jam_y"]) if m["jam"] else (None, None)
        )
        return {
            "scenario": "sentinel",
            "dataset": self.name,
            "episode": self.eid,
            "t": round(t, 1),
            "duration": self.duration,
            "progress": round(t / self.duration, 3),
            "playing": int(playing),
            "speed": speed,
            "spoofed": ", ".join(f"UAV {v}" for v in m["spoofed"]) or "none",
            "jam_lon": jam_lon,
            "jam_lat": jam_lat,
            "jam_radius": m["jam_radius"] if m["jam"] else None,
            "jam_active": int(bool(m["jam"]) and t >= m["jam_onset"]),
            "route": self.route,
        }

    def _telemetry(self, ticks):
        n, steps = self.n, self.steps
        lon, lat = to_lonlat(ticks["x"], ticks["y"])
        gnss_lon, gnss_lat = to_lonlat(ticks["gx"], ticks["gy"])
        v = ticks[["vx", "vy", "vz"]].to_numpy(float)
        acc = np.gradient(v.reshape(steps, n, 3), self.dt, axis=0).reshape(-1, 3)
        heading = np.arctan2(v[:, 0], v[:, 1])  # clockwise from north
        forward = acc[:, 0] * np.sin(heading) + acc[:, 1] * np.cos(heading)
        lateral = acc[:, 0] * np.cos(heading) - acc[:, 1] * np.sin(heading)
        return pd.DataFrame(
            {
                "vehicle": ticks["vehicle"],
                "agent": [NAMES[c] for c in ticks["cluster"]],
                "status": np.asarray(STATUS)[ticks["status"]],
                "flagged": self._flagged(ticks),
                "lon": lon.round(7),
                "lat": lat.round(7),
                "alt": ticks["z"].round(2),
                "gnss_lon": gnss_lon.round(7),
                "gnss_lat": gnss_lat.round(7),
                "pitch": -np.degrees(np.arctan2(forward, G)).round(1),
                "roll": np.degrees(np.arctan2(lateral, G)).round(1),
                "yaw": (np.degrees(heading) % 360).round(1),
                "speed": np.hypot(v[:, 0], v[:, 1]).round(2),
            }
        )

    def _flagged(self, ticks):
        """1 if any agent flagged the vehicle in the latest finished window; None if unsupervised."""
        if self.messages is None:
            return None
        nw = self.steps // self.per
        flags = np.zeros((nw, self.n + 1), dtype=int)
        for w, f in zip(self.messages["window"], self.messages["flags"]):
            flags[w, np.asarray(f, dtype=int)] = 1
        done = np.repeat((np.arange(self.steps) + 1) // self.per - 1, self.n)
        return np.where(done >= 0, flags[done.clip(0), ticks["vehicle"].to_numpy()], 0)

    def _windows(self, win):
        win = win.drop(
            columns=[c for c in win.columns if c.startswith(EMB)] + ["cluster"]
        )
        win.insert(0, "t", (win["t_end"] - self.dt).round(1))
        win["status"] = np.asarray(STATUS)[win.pop("status3")]
        return win.sort_values(["t", "vehicle"], ignore_index=True).round(3)

    def _messages(self):
        if self.messages is None:
            return pd.DataFrame({"t": []})
        m = self.messages
        return pd.DataFrame(
            {
                "t": ((m["window"] + 1) * WIDTH - self.dt).round(1),
                "window": m["window"],
                "agent": [NAMES[a] for a in m["agent"]],
                "flags": [", ".join(map(str, f)) for f in m["flags"]],
                "confidence": m["confidence"].round(2),
                "action": m["action"],
                "message": m["message"],
            }
        ).sort_values(["t", "agent"], ignore_index=True)

    def _agents(self, latest):
        cluster = clusters(self.n)
        ids = {NAMES[k]: np.flatnonzero(cluster == k) + 1 for k in np.unique(cluster)}
        span = {a: f"{v.min()}-{v.max()}" for a, v in ids.items()}
        return latest.assign(vehicles=latest["agent"].map(span))[
            ["agent", "vehicles", "flags", "confidence", "action", "message"]
        ]

    def _events(self, ticks):
        m, rows = self.meta, []
        if m["jam"]:
            rows.append(
                (
                    m["jam_onset"],
                    "jam",
                    None,
                    f"Jammer switched on ({m['jam_radius']:.0f} m zone)",
                )
            )
        for v, onset, rate in zip(m["spoofed"], m["spoof_onset"], m["spoof_rate"]):
            rows.append(
                (
                    onset,
                    "spoof",
                    v,
                    f"GNSS spoofing starts on UAV {v} ({rate:.2f} m/s drift)",
                )
            )

        jammed = (ticks["status"].to_numpy() == JAMMED).reshape(self.steps, self.n)
        change = np.diff(jammed.astype(int), axis=0, prepend=0)
        for k, i in zip(*np.nonzero(change)):
            verb = "enters" if change[k, i] > 0 else "leaves"
            rows.append(
                (k * self.dt, "zone", i + 1, f"UAV {i + 1} {verb} the jamming zone")
            )

        if self.messages is not None:
            before = set()
            for w, group in self.messages.groupby("window"):
                by = {}
                for a, f, c in zip(group["agent"], group["flags"], group["confidence"]):
                    for v in f:
                        by.setdefault(int(v), []).append((NAMES[a], c))
                t = (w + 1) * WIDTH - self.dt
                for v in sorted(by.keys() - before):
                    who = ", ".join(a for a, _ in by[v])
                    conf = max(c for _, c in by[v])
                    rows.append(
                        (
                            t,
                            "flag",
                            v,
                            f"Agent {who} flags UAV {v} (confidence {conf:.2f})",
                        )
                    )
                for v in sorted(before - by.keys()):
                    rows.append((t, "clear", v, f"UAV {v} no longer flagged"))
                before = set(by)
        events = pd.DataFrame(rows, columns=["t", "kind", "vehicle", "text"])
        return events.assign(t=events["t"].astype(float).round(1)).sort_values(
            "t", ignore_index=True
        )


def _system(latest):
    return pd.DataFrame(
        {
            "vehicle": latest["vehicle"],
            "delivery": latest["pdr"].round(2),
            "neighbours": latest["n_nbrs"].round(1),
            "latency_ms": latest["latency"].round(0),
            "rssi_dbm": latest["rssi_mean"].round(0),
            "residual_m": latest["res_mean"].round(2),
            "jitter_m": latest["gnss_jitter"].round(2),
        }
    )


def _route():
    a, b = LOOP
    theta = np.linspace(0, 2 * np.pi, 97)
    lon, lat = to_lonlat(a * np.cos(theta), b * np.sin(theta))
    return np.column_stack([lon, lat]).round(6).tolist()

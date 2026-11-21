"""
Local ENU metres to map telemetry, shared by every scenario that publishes to the map.
"""

import numpy as np
import pandas as pd

from swarm_squad import config

G = 9.81


def to_lonlat(x, y):
    """Local ENU metres to (lon, lat) around `config.ORIGIN`."""
    lon0, lat0 = config.ORIGIN
    x, y = np.asarray(x, float), np.asarray(y, float)
    return lon0 + x / (111_320 * np.cos(np.radians(lat0))), lat0 + y / 110_540


def telemetry(p, v, a=None, **columns):
    """
    One telemetry row per vehicle from ENU positions, velocities and accelerations (metres).

    Yaw is the heading of the horizontal velocity, clockwise from north. Pitch and roll
    are the tilt a multirotor needs for acceleration `a` (level when it is None). Extra
    keyword columns are added as given; `vehicle` defaults to 1..n.
    """
    p, v = np.atleast_2d(np.asarray(p, float)), np.atleast_2d(np.asarray(v, float))
    heading = np.arctan2(v[:, 0], v[:, 1])
    pitch = roll = np.zeros(len(p))
    if a is not None:
        a = np.atleast_2d(np.asarray(a, float))
        forward = a[:, 0] * np.sin(heading) + a[:, 1] * np.cos(heading)
        lateral = a[:, 0] * np.cos(heading) - a[:, 1] * np.sin(heading)
        pitch = -np.degrees(np.arctan2(forward, G))
        roll = np.degrees(np.arctan2(lateral, G))
    lon, lat = to_lonlat(p[:, 0], p[:, 1])
    extra = {
        k: c if c is None or np.isscalar(c) else np.asarray(c)
        for k, c in columns.items()
    }
    return pd.DataFrame(
        {
            "vehicle": extra.pop("vehicle", np.arange(1, len(p) + 1)),
            **extra,
            "lon": lon.round(7),
            "lat": lat.round(7),
            "alt": p[:, 2].round(2),
            "pitch": pitch.round(1),
            "roll": roll.round(1),
            "yaw": (np.degrees(heading) % 360).round(1),
            "speed": np.hypot(v[:, 0], v[:, 1]).round(2),
        }
    )

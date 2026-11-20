# Data Management Guide

Simulations publish to a SQLite store, and the web app reads from it. The store lives at
`~/.swarm_squad/swarm_squad.db` unless `DATABASE_PATH` is set in `.env`.

## Publishing from a simulation

```python
from swarm_squad import store

store.write(
    "telemetry",
    {
        "vehicle": [1, 2, 3],
        "lon": [-81.0490, -81.0491, -81.0489],
        "lat": [29.1890, 29.1891, 29.1889],
        "alt": [50.0, 51.0, 52.0],
        "pitch": 0.0,  # degrees
        "yaw": [0.0, 90.0, 180.0],  # degrees clockwise from north
        "roll": 0.0,  # degrees
        "speed": [6.0, 6.1, 5.9],  # m/s
    },
)
```

`store.write(table, rows)` takes a DataFrame or a dict of columns. Columns follow the first write, so a
simulation can publish whatever fields it has. `store.read(table)` returns a DataFrame (empty if nothing
was written) and `store.reset()` drops every table.

## Tables

Snapshot tables hold the current frame and are replaced atomically on every write, so readers never see
a half-written frame:

| Table       | One row per    | Read by                         |
| ----------- | -------------- | ------------------------------- |
| `telemetry` | vehicle        | map (via WebSocket), data page  |
| `mission`   | the simulation | map (scene overlays), data page |
| `agent`     | LLM supervisor | chat page, data page            |
| `system`    | vehicle        | data page                       |

Log tables grow until `store.reset()`:

| Table     | One row per                | Read by   |
| --------- | -------------------------- | --------- |
| `message` | supervisor message         | chat page |
| `event`   | fault onset, zone, or flag | log page  |
| `window`  | vehicle per 2 s window     | plot page |

### Telemetry columns the map understands

`vehicle`, `lon`, `lat`, `alt` place the 3D drone; `pitch`, `roll`, `yaw` orient it. Optional columns add
overlays: `status` (`nominal`, `jammed`, `spoofed`) colours the ground ring, `flagged` (0/1) draws the
LLM-flag halo, and `gnss_lon`/`gnss_lat` draw the reported GNSS position when it is more than 3 m off.

### Mission columns the map understands

`route` (JSON list of `[lon, lat]`) draws the mission loop; `jam_lon`, `jam_lat`, `jam_radius` (m) and
`jam_active` (0/1) draw the jamming zone; `t` shows the simulation clock.

## Example scripts

- `scripts/boids.py`: flocking simulation
- `scripts/formation.py`: communication-aware formation control
- `scripts/sentinel/`: formation under GNSS spoofing and jamming with LLM supervisors

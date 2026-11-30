# Data Management Guide

Simulations publish to a SQLite store, and the web app reads from it. The store is the only link
between them: the app imports nothing from any scenario. It lives at `~/.swarm_squad/swarm_squad.db`
unless `DATABASE_PATH` is set in `.env`.

## Publishing from a simulation

```python
import numpy as np

from swarm_squad import geo, store

store.begin("my-scenario", agents=3)  # clears the previous run and names the new one

p = np.array([[0.0, 0.0, 50.0], [10.0, 0.0, 51.0], [0.0, 10.0, 52.0]])  # metres east, north, up
v = np.array([[0.0, 6.0, 0.0], [6.0, 0.0, 0.0], [0.0, -6.0, 0.0]])  # m/s
store.write("telemetry", geo.telemetry(p, v))  # lon/lat/alt, heading, speed (and attitude if given accelerations)
store.write("mission", [{"scenario": "my-scenario", "t": 1.0}])
store.write("metric", [{"t": 1.0, "Mean speed (m/s)": 6.0}])
```

`store.begin(scenario, **info)` drops every table and writes the first `mission` row, so the pages only
show the run that just started. `store.write(table, rows)` takes a DataFrame or a dict of columns; columns
follow the first write, so a simulation can publish whatever fields it has. `store.read(table)` returns a
DataFrame (empty if nothing was written). `geo.telemetry` turns positions and velocities in metres around
the map origin into map telemetry.

## Tables

Snapshot tables hold the current frame and are replaced atomically on every write, so readers never see
a half-written frame:

| Table       | One row per    | Read by                                 |
| ----------- | -------------- | --------------------------------------- |
| `telemetry` | vehicle        | map (via WebSocket), data page          |
| `mission`   | the simulation | map (status badge, overlays), data page |
| `agent`     | LLM agent      | chat page, data page                    |
| `system`    | vehicle        | data page                               |

Log tables grow until the next `store.begin`:

| Table     | One row per                | Read by   |
| --------- | -------------------------- | --------- |
| `message` | agent message              | chat page |
| `event`   | something worth a log line | log page  |
| `metric`  | time step (and vehicle)    | plot page |

### Telemetry columns the map understands

`vehicle`, `lon`, `lat`, `alt` place the 3D drone; `pitch`, `roll`, `yaw` orient it. Optional columns add
overlays: `status` (`nominal`, `jammed`, `spoofed`) colours the ground ring, `flagged` (0/1) draws the
LLM-flag halo, and `gnss_lon`/`gnss_lat` draw the reported GNSS position when it is more than 3 m off.

### Mission columns the map understands

`scenario` and `t` show in the status badge; `route` (JSON list of `[lon, lat]`) draws a mission loop;
`jam_lon`, `jam_lat`, `jam_radius` (m) and `jam_active` (0/1) draw a jamming zone.

### Metric columns the plot page understands

`t` is the time axis and every other numeric column is a selectable metric. With a `vehicle` column the
page draws one line per vehicle, and with `vehicle` plus `status` it adds a status heatmap (`flagged`
rows get rings). Name metrics the way they should read on the page, e.g. `"Mean speed (m/s)"`.

## Scenarios

- `scripts/boids/`: flocking simulation
- `scripts/formation/`: communication-aware formation control
- `scripts/sentinel/`: formation under GNSS spoofing and jamming with LLM supervisors

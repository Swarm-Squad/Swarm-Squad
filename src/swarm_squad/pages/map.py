import dash
import dash_mantine_components as dmc
from dash import Input, Output, State, callback, ctx, dcc, html, no_update
from dash_iconify import DashIconify

from swarm_squad import store
from swarm_squad.scripts.sentinel import dataset, replay
from swarm_squad.utils.map_fetcher import read_map_html

dash.register_page(
    __name__,
    path="/map",
    order=1,
    title="Map | Swarm Squad",
    description="Interactive map for swarm intelligence",
)

# Load map content once when the module is imported
MAP_CONTENT = read_map_html()
SPEEDS = ["0.5", "1", "2", "4"]


def episode_options(name):
    options = []
    for e in dataset.episodes(name).itertuples():
        tags = (
            [f"spoofed UAV {', '.join(map(str, e.spoofed))}"] if len(e.spoofed) else []
        )
        tags += ["jammer"] if e.jam else []
        tags = (tags or ["no faults"]) + (["LLM"] if e.supervised else [])
        options.append(
            {"value": str(e.episode), "label": f"#{e.episode} · {' · '.join(tags)}"}
        )
    return options


def replay_panel():
    names = dataset.datasets()
    if not names:
        return None
    name = "train" if "train" in names else names[0]
    return dmc.Group(
        [
            DashIconify(icon="mdi:radar", width=20, color="white"),
            dmc.Text("Sentinel replay", c="white", size="sm", fw=600),
            dmc.Select(
                id="replay-dataset",
                data=names,
                value=name,
                w=100,
                size="xs",
                allowDeselect=False,
            ),
            dmc.Select(
                id="replay-episode",
                data=episode_options(name),
                value="0",
                w=280,
                size="xs",
                searchable=True,
                allowDeselect=False,
            ),
            dmc.ActionIcon(
                DashIconify(icon="mdi:play", width=20),
                id="replay-toggle",
                variant="filled",
                size="lg",
            ),
            dmc.SegmentedControl(
                id="replay-speed",
                data=[{"value": s, "label": f"{s}×"} for s in SPEEDS],
                value="1",
                size="xs",
            ),
            dmc.Progress(id="replay-progress", value=0, w=160, size="sm"),
            dmc.Text("--", id="replay-clock", c="dimmed", size="xs", w=80),
            dcc.Interval(id="replay-poll", interval=500),
        ],
        gap="sm",
        className="replay-panel",
    )


def layout(**_):
    return html.Div(
        dmc.Stack(
            [
                replay_panel(),
                dmc.Paper(
                    html.Iframe(srcDoc=MAP_CONTENT, className="map-frame"),
                    shadow="lg",
                    radius="md",
                    withBorder=True,
                    className="map-paper",
                ),
            ],
            align="center",
            gap="sm",
        ),
        className="map-page",
    )


@callback(
    Output("replay-episode", "data"),
    Output("replay-episode", "value"),
    Input("replay-dataset", "value"),
)
def list_episodes(name):
    return episode_options(name), "0"


@callback(
    Output("replay-toggle", "children"),
    Input("replay-toggle", "n_clicks"),
    Input("replay-speed", "value"),
    State("replay-dataset", "value"),
    State("replay-episode", "value"),
)
def control(clicks, speed, name, episode):
    state = replay.status()
    selected = (name, int(episode))
    current = state.get("playing") and (state["dataset"], state["episode"]) == selected
    if ctx.triggered_id == "replay-toggle" and clicks:
        if current:
            replay.pause()
            return DashIconify(icon="mdi:play", width=20)
        replay.play(name, int(episode), float(speed))
        return DashIconify(icon="mdi:pause", width=20)
    if ctx.triggered_id == "replay-speed" and current:
        replay.play(name, int(episode), float(speed))
    return no_update


@callback(
    Output("replay-progress", "value"),
    Output("replay-clock", "children"),
    Output("replay-toggle", "children", allow_duplicate=True),
    Input("replay-poll", "n_intervals"),
    prevent_initial_call=True,
)
def follow(_):
    mission = store.read("mission")
    if mission.empty or "progress" not in mission:
        return 0, "--", no_update
    m = mission.iloc[0]
    icon = DashIconify(icon="mdi:pause" if m["playing"] else "mdi:play", width=20)
    return 100 * m["progress"], f"{m['t']:.1f} / {m['duration']:.0f} s", icon

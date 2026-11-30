import dash
import dash_mantine_components as dmc
from dash import Input, Output, callback, dcc, html
from dash_iconify import DashIconify

from swarm_squad import store

dash.register_page(
    __name__,
    path="/log",
    order=5,  # Last page
    title="Log | Swarm Squad",
    description="Timeline of faults and supervisor decisions",
)

# event kind -> (filter group, colour, icon)
KINDS = {
    "spoof": ("faults", "red", "mdi:crosshairs-gps"),
    "jam": ("faults", "yellow", "mdi:access-point-network-off"),
    "zone": ("zone", "orange", "mdi:map-marker-radius"),
    "flag": ("llm", "blue", "mdi:flag"),
    "clear": ("llm", "gray", "mdi:flag-off"),
}
GROUPS = {"faults": "Fault onsets", "zone": "Jam zone entries", "llm": "LLM flags"}

layout = html.Div(
    [
        dcc.Interval(id="log-poll", interval=1000),
        html.Div(className="illumination-1"),
        html.Div(className="illumination-2"),
        html.Div(className="stars"),
        dmc.Container(
            [
                dmc.Group(
                    [
                        dmc.Stack(
                            [
                                dmc.Title("Event log", c="white", order=2),
                                dmc.Text(
                                    "What happened to the swarm, newest first.",
                                    c="dimmed",
                                    size="sm",
                                ),
                            ],
                            gap=0,
                        ),
                        dmc.Group(
                            dmc.ChipGroup(
                                [
                                    dmc.Chip(label, value=group, size="xs")
                                    for group, label in GROUPS.items()
                                ],
                                id="log-filter",
                                multiple=True,
                                value=list(GROUPS),
                            ),
                            gap="xs",
                        ),
                    ],
                    justify="space-between",
                ),
                dmc.Paper(
                    dmc.ScrollArea(html.Div(id="log-timeline"), h="68vh"),
                    p="lg",
                    mt="md",
                    radius="md",
                    className="glass-card",
                ),
            ],
            size="md",
            className="panel-container",
        ),
    ],
    className="panel-page",
)


@callback(
    Output("log-timeline", "children"),
    Input("log-poll", "n_intervals"),
    Input("log-filter", "value"),
)
def refresh(_, groups):
    events = store.read("event")
    if events.empty:
        return dmc.Text(
            "No events yet. They appear here while a simulation is running.",
            c="dimmed",
            size="sm",
        )
    rows = [
        e
        for e in events.iloc[::-1].itertuples()
        if KINDS.get(e.kind, ("",))[0] in groups
    ]
    return dmc.Timeline(
        [
            dmc.TimelineItem(
                dmc.Text(f"t = {e.t:.1f} s", c="dimmed", size="xs"),
                title=dmc.Text(e.text, c="white", size="sm"),
                bullet=dmc.ThemeIcon(
                    DashIconify(icon=KINDS[e.kind][2], width=14),
                    color=KINDS[e.kind][1],
                    radius="xl",
                    size=24,
                ),
            )
            for e in rows
        ],
        bulletSize=24,
        lineWidth=2,
    )

import dash
import dash_mantine_components as dmc
from dash import Input, Output, State, callback, dcc, html
from dash.exceptions import PreventUpdate

from swarm_squad import store

dash.register_page(
    __name__,
    path="/chat",
    order=4,
    title="Chat | Swarm Squad",
    description="Conversation between the LLM supervisor agents",
)

AGENT_COLORS = {"A": "blue", "B": "grape", "C": "teal"}
ACTION_COLORS = {"hold": "gray", "reroute": "yellow", "distrust": "red"}
EMPTY = dcc.Markdown(
    "No supervisor messages yet. Replay an episode marked **LLM** on the map, or "
    "supervise a dataset with `swarm-squad run sentinel supervise`."
)

layout = html.Div(
    [
        dcc.Interval(id="chat-poll", interval=1000),
        dcc.Store(id="chat-seen"),
        html.Div(className="illumination-1"),
        html.Div(className="illumination-2"),
        html.Div(className="stars"),
        dmc.Container(
            [
                dmc.Title("Supervisor chat", c="white", order=2),
                dmc.Text(
                    "Three LLM agents each watch a cluster of UAVs and compare notes every 2 s.",
                    c="dimmed",
                    size="sm",
                ),
                dmc.Grid(
                    [
                        dmc.GridCol(
                            dmc.Stack(id="chat-agents", gap="sm"),
                            span={"base": 12, "md": 4},
                        ),
                        dmc.GridCol(
                            dmc.ScrollArea(
                                dmc.Stack(id="chat-log", gap="xs"), h="72vh"
                            ),
                            span={"base": 12, "md": 8},
                        ),
                    ],
                    gutter="lg",
                    mt="md",
                ),
            ],
            size="xl",
            className="panel-container",
        ),
    ],
    className="panel-page",
)


def flag_badges(flags):
    return [
        dmc.Badge(f"UAV {f}", color="red", variant="light", size="sm")
        for f in str(flags or "").split(", ")
        if f
    ]


def agent_card(a):
    return dmc.Paper(
        dmc.Stack(
            [
                dmc.Group(
                    [
                        dmc.Avatar(
                            a.agent, color=AGENT_COLORS.get(a.agent), radius="xl"
                        ),
                        dmc.Text(f"Agent {a.agent}", fw=600, c="white"),
                        dmc.Text(f"UAVs {a.vehicles}", c="dimmed", size="sm"),
                        dmc.Badge(
                            a.action,
                            color=ACTION_COLORS.get(a.action, "gray"),
                            variant="outline",
                        ),
                    ],
                    gap="sm",
                ),
                dmc.Group(
                    flag_badges(a.flags)
                    or [dmc.Text("No flags", c="dimmed", size="xs")],
                    gap=4,
                ),
                dmc.Progress(
                    value=100 * a.confidence, size="sm", color=AGENT_COLORS.get(a.agent)
                ),
                dmc.Text(a.message, c="gray.4", size="sm", lineClamp=4),
            ],
            gap="xs",
        ),
        p="md",
        radius="md",
        className="glass-card",
    )


def bubble(m):
    return dmc.Paper(
        dmc.Group(
            [
                dmc.Avatar(
                    m.agent, color=AGENT_COLORS.get(m.agent), radius="xl", size="sm"
                ),
                dmc.Stack(
                    [
                        dmc.Group(
                            [
                                dmc.Text(
                                    f"Agent {m.agent}", fw=600, c="white", size="sm"
                                ),
                                dmc.Text(f"t = {m.t:.0f} s", c="dimmed", size="xs"),
                                *flag_badges(m.flags),
                                dmc.Badge(
                                    m.action,
                                    color=ACTION_COLORS.get(m.action, "gray"),
                                    variant="outline",
                                    size="sm",
                                ),
                                dmc.Text(
                                    f"confidence {m.confidence:.2f}",
                                    c="dimmed",
                                    size="xs",
                                ),
                            ],
                            gap=6,
                        ),
                        dmc.Text(m.message or "(no message)", c="gray.3", size="sm"),
                    ],
                    gap=2,
                    style={"flex": 1},
                ),
            ],
            align="flex-start",
            wrap="nowrap",
        ),
        p="sm",
        radius="md",
        className="glass-card",
    )


@callback(
    Output("chat-agents", "children"),
    Output("chat-log", "children"),
    Output("chat-seen", "data"),
    Input("chat-poll", "n_intervals"),
    State("chat-seen", "data"),
)
def refresh(_, seen):
    messages = store.read("message")
    if len(messages) == seen and seen is not None:
        raise PreventUpdate
    if messages.empty:
        return (
            [],
            [dmc.Alert(EMPTY, color="dark", variant="filled", className="empty-hint")],
            0,
        )
    agents = [agent_card(a) for a in store.read("agent").itertuples()]
    return agents, [bubble(m) for m in messages.iloc[::-1].itertuples()], len(messages)

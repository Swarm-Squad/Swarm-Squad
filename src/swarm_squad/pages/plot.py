import base64

import dash
import dash_mantine_components as dmc
import pandas as pd
import plotly.graph_objects as go
from dash import Input, Output, callback, dcc, html

from swarm_squad import store
from swarm_squad.components.table_component import create_data_table
from swarm_squad.scripts.sentinel import dataset
from swarm_squad.scripts.sentinel.features import LABELS, NUMERIC

dash.register_page(
    __name__,
    path="/plot",
    order=3,
    title="Plot | Swarm Squad",
    description="Live telemetry features and classifier results",
)

STATUS_COLORS = {"nominal": "#98C379", "jammed": "#E5C07B", "spoofed": "#E06C75"}
CODES = {"nominal": 0, "jammed": 1, "spoofed": 2}
HINT = dcc.Markdown(
    "No results yet. Generate them with `uv run python experiments/sentinel/run.py` "
    "after `swarm-squad run sentinel generate`."
)


def graph(id_):
    return dcc.Graph(id=id_, config={"displayModeBar": False}, style={"height": "34vh"})


layout = html.Div(
    [
        dcc.Interval(id="plot-poll", interval=2000),
        html.Div(className="illumination-1"),
        html.Div(className="illumination-2"),
        html.Div(className="stars"),
        dmc.Container(
            dmc.Tabs(
                [
                    dmc.TabsList(
                        [
                            dmc.TabsTab("Live", value="live"),
                            dmc.TabsTab("Results", value="results"),
                        ]
                    ),
                    dmc.TabsPanel(
                        dmc.Stack(
                            [
                                dmc.Paper(
                                    graph("plot-status"),
                                    p="xs",
                                    radius="md",
                                    className="glass-card",
                                ),
                                dmc.Paper(
                                    [
                                        dmc.Select(
                                            id="plot-feature",
                                            data=[
                                                {"value": f, "label": LABELS[f]}
                                                for f in NUMERIC
                                            ],
                                            value="res_mean",
                                            w=300,
                                            size="xs",
                                            allowDeselect=False,
                                        ),
                                        graph("plot-trace"),
                                    ],
                                    p="xs",
                                    radius="md",
                                    className="glass-card",
                                ),
                            ],
                            gap="sm",
                            pt="sm",
                        ),
                        value="live",
                    ),
                    dmc.TabsPanel(
                        html.Div(id="plot-results", style={"paddingTop": 12}),
                        value="results",
                    ),
                ],
                id="plot-tabs",
                value="live",
            ),
            size="xl",
            className="panel-container",
        ),
    ],
    className="panel-page",
)


def themed(fig, title):
    return fig.update_layout(
        title=dict(text=title, font=dict(size=14)),
        template="plotly_dark",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        margin=dict(l=50, r=20, t=40, b=35),
    )


def status_figure(win):
    grid = win.assign(code=win["status"].map(CODES)).pivot_table(
        index="vehicle", columns="t", values="code", aggfunc="max"
    )
    fig = go.Figure(
        go.Heatmap(
            z=grid.to_numpy(float),
            x=grid.columns,
            y=[f"UAV {v}" for v in grid.index],
            zmin=0,
            zmax=2,
            colorscale=[
                [0, STATUS_COLORS["nominal"]],
                [0.5, STATUS_COLORS["jammed"]],
                [1, STATUS_COLORS["spoofed"]],
            ],
            showscale=False,
            xgap=1,
            ygap=1,
            hovertemplate="%{y}, t = %{x} s<extra></extra>",
        )
    )
    if "flag_any" in win and win["flag_any"].notna().any():
        flagged = win[win["flag_any"] == 1]
        fig.add_scatter(
            x=flagged["t"],
            y=[f"UAV {v}" for v in flagged["vehicle"]],
            mode="markers",
            marker=dict(
                symbol="circle-open", size=9, color="#61AFEF", line=dict(width=2)
            ),
            name="flagged by LLM",
            hoverinfo="skip",
        )
    fig.update_layout(showlegend=False, xaxis_title="t (s)")
    return themed(
        fig,
        "Ground truth (green nominal, yellow jammed, red spoofed) and LLM flags (blue rings)",
    )


def trace_figure(win, feature, events):
    fig = go.Figure()
    for v, rows in win.groupby("vehicle"):
        fig.add_scatter(
            x=rows["t"],
            y=rows[LABELS[feature]],
            mode="lines+markers",
            name=f"UAV {v}",
            line=dict(width=1.5),
            marker=dict(size=6, color=[STATUS_COLORS[s] for s in rows["status"]]),
        )
    for e in events.itertuples():
        if e.kind in ("spoof", "jam"):
            fig.add_vline(
                x=e.t,
                line_dash="dash",
                line_color=STATUS_COLORS["spoofed" if e.kind == "spoof" else "jammed"],
                annotation_text=f"UAV {int(e.vehicle)} spoofed"
                if e.kind == "spoof"
                else "jammer on",
                annotation_font_size=10,
            )
    fig.update_layout(xaxis_title="t (s)", legend=dict(font=dict(size=10)))
    return themed(
        fig, f"{LABELS[feature]} per 2 s window (markers coloured by true status)"
    )


@callback(
    Output("plot-status", "figure"),
    Output("plot-trace", "figure"),
    Input("plot-poll", "n_intervals"),
    Input("plot-feature", "value"),
)
def live(_, feature):
    win = store.read("metric")
    if win.empty:
        empty = themed(
            go.Figure(), "Waiting for a sentinel replay (start one on the map page)"
        )
        return empty, empty
    return status_figure(win), trace_figure(win, feature, store.read("event"))


@callback(Output("plot-results", "children"), Input("plot-tabs", "value"))
def results(tab):
    if tab != "results":
        return dash.no_update
    folder = dataset.DIR / "results"
    figures = sorted((folder / "figures").glob("*.png"))
    if not figures:
        return dmc.Alert(HINT, color="dark", variant="filled", className="empty-hint")
    cards = [
        dmc.Paper(
            [
                dmc.Text(
                    f.stem.replace("_", " ").capitalize(),
                    c="white",
                    size="sm",
                    fw=600,
                    mb=6,
                ),
                html.Img(
                    src="data:image/png;base64,"
                    + base64.b64encode(f.read_bytes()).decode(),
                    className="result-figure",
                ),
            ],
            p="sm",
            radius="md",
            className="glass-card",
        )
        for f in figures
    ]
    summary = folder / "tables" / "summary.csv"
    table = (
        [create_data_table(pd.read_csv(summary), "results-summary")]
        if summary.exists()
        else []
    )
    return dmc.Stack(
        [*table, dmc.SimpleGrid(cards, cols={"base": 1, "md": 2}, spacing="md")]
    )

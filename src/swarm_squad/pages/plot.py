import dash
import dash_mantine_components as dmc
import pandas as pd
import plotly.graph_objects as go
from dash import Input, Output, callback, dcc, html

from swarm_squad import store

dash.register_page(
    __name__,
    path="/plot",
    order=3,
    title="Plot | Swarm Squad",
    description="Live metrics of the running simulation",
)

STATUS_COLORS = {"nominal": "#98C379", "jammed": "#E5C07B", "spoofed": "#E06C75"}
CODES = {name: k for k, name in enumerate(STATUS_COLORS)}
KEYS = {"t", "vehicle"}  # axes, never offered as a metric
HIDDEN = {"display": "none"}


def graph(id_):
    return dcc.Graph(id=id_, config={"displayModeBar": False}, style={"height": "34vh"})


layout = html.Div(
    [
        dcc.Interval(id="plot-poll", interval=2000),
        html.Div(className="illumination-1"),
        html.Div(className="illumination-2"),
        html.Div(className="stars"),
        dmc.Container(
            dmc.Stack(
                [
                    dmc.Paper(
                        graph("plot-status"),
                        id="plot-status-card",
                        p="xs",
                        radius="md",
                        className="glass-card",
                        style=HIDDEN,
                    ),
                    dmc.Paper(
                        [
                            dmc.Select(
                                id="plot-metric",
                                data=[],
                                placeholder="Metric",
                                w=320,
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


def status_figure(metric):
    grid = metric.assign(code=metric["status"].map(CODES)).pivot_table(
        index="vehicle", columns="t", values="code", aggfunc="max"
    )
    fig = go.Figure(
        go.Heatmap(
            z=grid.to_numpy(float),
            x=grid.columns,
            y=[f"UAV {v}" for v in grid.index],
            zmin=0,
            zmax=len(CODES) - 1,
            colorscale=[
                [k / (len(CODES) - 1), c] for k, c in enumerate(STATUS_COLORS.values())
            ],
            showscale=False,
            xgap=1,
            ygap=1,
            hovertemplate="%{y}, t = %{x} s<extra></extra>",
        )
    )
    if "flagged" in metric:
        flagged = metric[metric["flagged"] == 1]
        fig.add_scatter(
            x=flagged["t"],
            y=[f"UAV {v}" for v in flagged["vehicle"]],
            mode="markers",
            marker=dict(
                symbol="circle-open", size=9, color="#61AFEF", line=dict(width=2)
            ),
            hoverinfo="skip",
        )
    fig.update_layout(showlegend=False, xaxis_title="t (s)")
    return themed(
        fig,
        "Status per vehicle (green nominal, yellow jammed, red spoofed; blue rings flagged)",
    )


def trace_figure(metric, name, events):
    fig = go.Figure()
    if "vehicle" in metric:
        for v, rows in metric.groupby("vehicle"):
            marker = dict(size=4)
            if "status" in rows:
                marker = dict(
                    size=6,
                    color=[STATUS_COLORS.get(s, "#ABB2BF") for s in rows["status"]],
                )
            fig.add_scatter(
                x=rows["t"],
                y=rows[name],
                mode="lines+markers",
                name=f"UAV {v}",
                line=dict(width=1.5),
                marker=marker,
            )
    else:
        fig.add_scatter(x=metric["t"], y=metric[name], mode="lines", name=name)
    if len(events):
        fig.add_scatter(
            x=events["t"],
            y=[1.0] * len(events),
            yaxis="y2",
            mode="markers",
            marker=dict(symbol="triangle-down", size=9, color="#61AFEF"),
            text=events["text"],
            hovertemplate="t = %{x} s<br>%{text}<extra></extra>",
            name="events",
        )
    fig.update_layout(
        xaxis_title="t (s)",
        legend=dict(font=dict(size=10)),
        yaxis2=dict(overlaying="y", range=[0, 1.05], visible=False),
    )
    return themed(fig, name)


@callback(
    Output("plot-status", "figure"),
    Output("plot-status-card", "style"),
    Output("plot-trace", "figure"),
    Output("plot-metric", "data"),
    Output("plot-metric", "value"),
    Input("plot-poll", "n_intervals"),
    Input("plot-metric", "value"),
)
def live(_, chosen):
    metric = store.read("metric")
    names = [
        c
        for c in metric.columns
        if c not in KEYS and pd.api.types.is_numeric_dtype(metric[c])
    ]
    if not names:
        empty = themed(
            go.Figure(), "Waiting for a running simulation to publish metrics"
        )
        return empty, HIDDEN, empty, [], None
    chosen = chosen if chosen in names else names[0]
    per_vehicle = {"vehicle", "status"} <= set(metric.columns)
    status = status_figure(metric) if per_vehicle else go.Figure()
    trace = trace_figure(metric, chosen, store.read("event"))
    return status, {} if per_vehicle else HIDDEN, trace, names, chosen

import dash
import dash_mantine_components as dmc
from dash import Input, Output, callback, dcc, html
from dash_iconify import DashIconify

from swarm_squad import store
from swarm_squad.components.table_component import create_data_table

dash.register_page(
    __name__,
    path="/data",
    order=2,
    title="Data | Swarm Squad",
    description="Data analysis and visualization",
)

# (store table, card title, icon, colour)
TABLES = [
    ("agent", "Agent Details", "carbon:events", "blue"),
    ("mission", "Mission Status", "carbon:center-circle", "green"),
    ("telemetry", "Telemetry Data", "carbon:network-4", "yellow"),
    ("system", "System Health", "carbon:activity", "red"),
]


def table_card(table, title, icon, color):
    return dmc.Card(
        children=[
            dmc.Title(
                [DashIconify(icon=icon, width=24, className="table-icon"), title],
                order=3,
                mb="md",
                c=color,
                className="table-title",
            ),
            dmc.MultiSelect(
                id=f"{table}-column-select",
                label="Choose columns to display",
                placeholder="All columns",
                searchable=True,
                clearable=True,
                nothingFoundMessage="No options found",
                style={"width": "100%", "zIndex": 1200},
                className="column-select",
                data=[],
                value=None,
            ),
            html.Div(id=f"{table}-table-container", className="table-container"),
        ],
        withBorder=True,
        shadow="sm",
        radius="md",
        className="table-card",
    )


layout = html.Div(
    [
        dcc.Interval(id="interval-component", interval=1000, n_intervals=0),
        html.Div(className="illumination-4"),
        html.Div(className="illumination-5"),
        html.Div(className="stars"),
        dmc.Container(
            [
                dmc.SimpleGrid(
                    cols=2,
                    spacing="lg",
                    className="tables-grid",
                    children=[table_card(*spec) for spec in TABLES],
                )
            ],
            fluid=True,
            className="data-container",
        ),
    ],
    className="data-page",
)


@callback(
    [Output(f"{t}-table-container", "children") for t, *_ in TABLES]
    + [Output(f"{t}-column-select", "data") for t, *_ in TABLES],
    [Input("interval-component", "n_intervals")]
    + [Input(f"{t}-column-select", "value") for t, *_ in TABLES],
)
def update_tables(_, *selected):
    tables, options = [], []
    for (table, *_), cols in zip(TABLES, selected):
        df = store.read(table)
        options.append(list(df.columns))
        if cols is not None:  # None = untouched, show everything
            df = df[[c for c in cols if c in df.columns]]
        empty = (
            "No columns selected"
            if cols == []
            else "Waiting for a simulation to publish data"
        )
        tables.append(create_data_table(df, table, empty))
    return tables + options

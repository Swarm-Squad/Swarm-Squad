import dash_mantine_components as dmc
from dash import dash_table


def create_data_table(df, id_prefix, empty="No columns selected"):
    """Create a styled DataTable component"""
    if df is None or df.empty or len(df.columns) == 0:
        return dmc.Alert(
            empty,
            title="Empty Dataset",
            color="dark",
            variant="filled",
            className="empty-dataset-alert",
        )

    return dash_table.DataTable(
        id=f"{id_prefix}-table",
        columns=[{"name": i, "id": i, "selectable": True} for i in df.columns],
        data=df.round(4).to_dict("records"),
        style_table={
            "overflowX": "auto",
            "overflowY": "auto",
            "maxHeight": "calc(100vh - 200px)",
            "backgroundColor": "transparent",
            "height": "100%",
            "width": "100%",
        },
        style_header={
            "backgroundColor": "rgba(30, 30, 30, 0.7)",
            "color": "white",
            "fontWeight": "bold",
            "position": "sticky",
            "top": 0,
            "zIndex": 1000,
            "textAlign": "center",
        },
        style_data={
            "backgroundColor": "rgba(50, 50, 50, 0.5)",
            "color": "white",
            "whiteSpace": "normal",
            "height": "auto",
            "textAlign": "center",
        },
        style_data_conditional=[
            {"if": {"row_index": "odd"}, "backgroundColor": "rgba(40, 40, 40, 0.5)"}
        ],
        style_cell={
            "textAlign": "center",
            "padding": "10px",
        },
        filter_action="native",  # Enable filtering
        sort_action="native",
        sort_mode="multi",
        page_action="none",  # Disable pagination
    )

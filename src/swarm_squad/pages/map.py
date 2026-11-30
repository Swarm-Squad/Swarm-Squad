import dash
import dash_mantine_components as dmc
from dash import html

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

layout = html.Div(
    dmc.Paper(
        html.Iframe(srcDoc=MAP_CONTENT, className="map-frame"),
        shadow="lg",
        radius="md",
        withBorder=True,
        className="map-paper",
    ),
    className="map-page",
)

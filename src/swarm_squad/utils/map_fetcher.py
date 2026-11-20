from pathlib import Path

from swarm_squad import config
from swarm_squad.utils.logger import get_logger

# Create module logger
logger = get_logger("map_fetcher")

MAP_COMPONENT_PATH = (
    Path(__file__).resolve().parent.parent / "components" / "map_component.html"
)


def get_error_html(message):
    """Generate error HTML when map can't be displayed"""
    return f"""
    <div id="map" style="width: 100%; height: 100%; display: flex; justify-content: center;
         align-items: center; color: white; font-family: Arial, sans-serif;">
        <div style="text-align: center; max-width: 80%;">
            <h2>Map Unavailable</h2>
            <p>{message}</p>
            <p>Get a free token at <a href="https://account.mapbox.com/access-tokens/"
               style="color: #3498db;" target="_blank">Mapbox</a></p>
            <p>Create a .env file in your current directory with:</p>
            <pre style="text-align: left; background: #222; padding: 10px; border-radius: 5px;">MAPBOX_ACCESS_TOKEN=your_token_here</pre>
        </div>
    </div>
    """


def read_map_html():
    """Read map HTML and inject the Mapbox token and map origin"""
    if not config.MAPBOX_TOKEN:
        logger.warning("No MAPBOX_ACCESS_TOKEN found in environment")
        return get_error_html(
            "Please set a valid MAPBOX_ACCESS_TOKEN in your .env file."
        )

    try:
        content = MAP_COMPONENT_PATH.read_text()
    except OSError as e:
        logger.error(f"Failed to read map component: {e}")
        return get_error_html(f"Error reading map component: {e}")
    lon, lat = config.ORIGIN
    return content.replace(
        "YOUR_MAPBOX_TOKEN_PLACEHOLDER", config.MAPBOX_TOKEN
    ).replace("MAP_ORIGIN_PLACEHOLDER", f"[{lon}, {lat}]")

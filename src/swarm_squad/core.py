"""
Core application setup for Swarm Squad Dash app.
"""

import socket

import dash
import dash_mantine_components as dmc
from dash import Dash, Input, Output, html

from swarm_squad.pages.footer import footer
from swarm_squad.pages.nav import navbar
from swarm_squad.utils.logger import get_logger
from swarm_squad.utils.websocket_manager import WebSocketManager

# Module logger
logger = get_logger("core")

DASH_PORT = 8050


def port_free(port, host="localhost"):
    """True if `port` can be bound, i.e. no other server holds it."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind((host, port))
            return True
        except OSError:
            return False


def create_app():
    """
    Factory function to create and configure the Dash application instance.
    """
    ws_manager = WebSocketManager()

    app = Dash(
        __name__,
        title="Swarm Squad",
        use_pages=True,
        update_title=False,
        suppress_callback_exceptions=True,
        prevent_initial_callbacks=True,
        meta_tags=[
            {
                "name": "description",
                "content": "A simulation framework for multi-agent systems.",
            },
            {
                "name": "keywords",
                "content": "Swarm Squad, Multi-agent systems, LLM, AI, Simulation, Dash",
            },
        ],
    )

    app.layout = dmc.MantineProvider(
        theme={
            "colorScheme": "dark",
            "primaryColor": "blue",
        },
        children=html.Div(
            [
                navbar(),
                html.Div(
                    dash.page_container,
                    id="page-content",
                    style={"minHeight": "100vh", "position": "relative"},
                ),
                footer,
            ]
        ),
    )

    register_callbacks(app)

    logger.debug("Dash application created successfully.")
    return app, ws_manager


def register_callbacks(app_instance):
    """
    Register application-level callbacks.
    """

    @app_instance.callback(
        Output("page-content", "className", allow_duplicate=True),
        Input("full-modal", "opened"),
        prevent_initial_call=True,
    )
    def toggle_content_blur(modal_opened):
        return "content-blur" if modal_opened else ""

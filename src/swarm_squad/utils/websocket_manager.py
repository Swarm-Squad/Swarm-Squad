import asyncio
import os
import threading

from swarm_squad.utils.logger import get_logger
from swarm_squad.utils.websocket_server import DroneWebsocketServer

logger = get_logger("websocket_manager")


class WebSocketManager:
    """Runs the WebSocket server on a daemon thread of the main (non-reloader) process."""

    def __init__(self):
        self.server = DroneWebsocketServer()
        self.thread = None

    def start_websocket(self):
        if os.environ.get("WERKZEUG_RUN_MAIN") == "true" or self.thread:
            return
        self.thread = threading.Thread(target=self._run, name="websocket", daemon=True)
        self.thread.start()

    def cleanup_websocket(self):
        self.server.stop()
        if self.thread:
            self.thread.join(timeout=2)

    def _run(self):
        try:
            asyncio.run(self.server.run())
        except OSError as e:
            logger.error(f"WebSocket server could not start: {e}")

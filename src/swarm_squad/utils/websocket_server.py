"""
WebSocket server that streams the store's current frame to the map.

Each message is `{"drones": [telemetry rows], "scene": mission row or {}}`,
sent only when the frame changes.
"""

import asyncio
import json

from websockets.asyncio.server import broadcast, serve

from swarm_squad import store
from swarm_squad.utils.logger import get_logger

logger = get_logger("websocket_server")

HOST, PORT = "localhost", 8051
POLL_SECONDS = 0.05


def frame():
    mission = _records(store.read("mission"))
    return json.dumps(
        {
            "drones": _records(store.read("telemetry")),
            "scene": mission[0] if mission else {},
        }
    )


def _records(df):
    return df.astype(object).where(df.notna(), None).to_dict("records")


class DroneWebsocketServer:
    def __init__(self, host=HOST, port=PORT):
        self.host, self.port = host, port
        self.clients = set()
        self.last = None
        self._loop = self._stopped = None

    async def run(self):
        self._loop, self._stopped = asyncio.get_running_loop(), asyncio.Event()
        async with serve(self._handle, self.host, self.port, compression=None):
            logger.info(f"WebSocket server running at ws://{self.host}:{self.port}")
            while not self._stopped.is_set():
                current = await asyncio.to_thread(frame)
                if current != self.last:
                    self.last = current
                    broadcast(self.clients, current)
                await asyncio.sleep(POLL_SECONDS)

    def stop(self):
        """Thread-safe: ask `run()` to close the server and return."""
        if self._loop:
            self._loop.call_soon_threadsafe(self._stopped.set)

    async def _handle(self, websocket):
        self.clients.add(websocket)
        try:
            if self.last:
                await websocket.send(self.last)
            await websocket.wait_closed()
        finally:
            self.clients.discard(websocket)

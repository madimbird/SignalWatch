"""Manage WebSocket subscribers and safe broadcast."""

import asyncio
import json
import logging
from typing import Any, Dict, List, Set

from fastapi import WebSocket
from starlette.websockets import WebSocketState

from signalwatch_api.config import Settings

logger = logging.getLogger(__name__)


class ConnectionManager:
    """
    Track active WebSockets and broadcast JSON-serializable messages.

    Per-client failures are contained so one slow browser cannot break the hub.
    """

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._clients: Set[WebSocket] = set()
        self._lock = asyncio.Lock()

    async def connect(self, websocket: WebSocket) -> None:
        """Accept handshake and register client."""
        await websocket.accept()
        async with self._lock:
            self._clients.add(websocket)

    async def disconnect(self, websocket: WebSocket) -> None:
        """Remove client after disconnect or error."""
        async with self._lock:
            self._clients.discard(websocket)

    async def broadcast_json(self, message: Dict[str, Any]) -> None:
        """
        Send the same payload to all connected clients.

        Skips clients that are closing and removes dead sockets; never raises
        to callers for individual send failures.
        """
        raw = json.dumps(message, default=_json_default)
        if len(raw.encode("utf-8")) > self._settings.max_ws_message_bytes:
            logger.warning("Skipping broadcast: payload exceeds max_ws_message_bytes")
            return

        async with self._lock:
            clients: List[WebSocket] = list(self._clients)

        dead: List[WebSocket] = []
        for ws in clients:
            try:
                if ws.client_state != WebSocketState.CONNECTED:
                    dead.append(ws)
                    continue
                await ws.send_text(raw)
            except Exception as exc:  # noqa: BLE001 — log and continue per client
                logger.debug("WebSocket send failed: %s", exc)
                dead.append(ws)

        if dead:
            async with self._lock:
                for ws in dead:
                    self._clients.discard(ws)


def _json_default(obj: Any) -> str:
    """ISO format datetimes for JSON."""
    if hasattr(obj, "isoformat"):
        return obj.isoformat()
    raise TypeError(f"Object of type {type(obj).__name__} is not JSON serializable")

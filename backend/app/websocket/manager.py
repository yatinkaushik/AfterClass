from collections import defaultdict
from collections.abc import Callable
from typing import NamedTuple

from fastapi import WebSocket
from starlette.websockets import WebSocketDisconnect


class Connection(NamedTuple):
    digest: str
    valid: Callable[[], bool]
    campus_id: int
    features: Callable[[], dict[str, bool]]


EVENT_FEATURES = {
    "blind_match_changed": {"blind_match"},
    "double_dates_changed": {"double_dates"}, "double_dates_access_changed": {"double_dates"},
    "moment_changed": {"campus_moments"}, "moment_access_changed": {"campus_moments"},
    "campus_hub_changed": {"campus_events", "study_buddy", "free_after_class"},
    "games_changed": {"games", "pass_the_aux", "date_planning"},
    "game_access_changed": {"games", "pass_the_aux", "date_planning"},
    "experiences_changed": {"music_chemistry", "date_planning"},
    "experience_access_changed": {"music_chemistry", "date_planning"},
}


class ConnectionManager:
    """Single-process, account-scoped invalidation hints."""

    def __init__(self) -> None:
        self._connections: dict[int, dict[WebSocket, Connection]] = defaultdict(dict)

    async def connect(self, user_id: int, websocket: WebSocket, connection: Connection) -> None:
        await websocket.accept()
        self._connections[user_id][websocket] = connection

    def disconnect(self, user_id: int, websocket: WebSocket) -> None:
        connections = self._connections.get(user_id)
        if connections is not None:
            connections.pop(websocket, None)
            if not connections:
                self._connections.pop(user_id, None)

    def online_users(self) -> set[int]:
        return set(self._connections)

    async def close(self, user_id: int, socket: WebSocket) -> None:
        self.disconnect(user_id, socket)
        try:
            await socket.close(code=4401)
        except (RuntimeError, WebSocketDisconnect):
            pass

    async def close_session(self, user_id: int, digest: str) -> None:
        for socket, connection in list(self._connections.get(user_id, {}).items()):
            if connection.digest == digest:
                await self.close(user_id, socket)

    async def close_invalid(self, user_id: int) -> None:
        for socket, connection in list(self._connections.get(user_id, {}).items()):
            if not connection.valid():
                await self.close(user_id, socket)

    async def send_to_user(self, user_id: int, event_type: str, payload: dict, *, campus_id: int = 0) -> None:
        for socket, connection in list(self._connections.get(user_id, {}).items()):
            if campus_id and connection.campus_id != campus_id:
                continue
            if not connection.valid():
                await self.close(user_id, socket)
                continue
            required = EVENT_FEATURES.get(event_type)
            if required and not required.intersection(key for key, enabled in connection.features().items() if enabled):
                continue
            try:
                await socket.send_json({"type": event_type, "payload": payload})
            except (RuntimeError, WebSocketDisconnect):
                self.disconnect(user_id, socket)

    async def refresh_features(self, campus_id: int) -> None:
        for user_id in list(self._connections):
            await self.send_to_user(user_id, "features_changed", {}, campus_id=campus_id)

    async def revoke_game_views(self, user_ids) -> None:
        for user_id in user_ids:
            if user_id in self._connections:
                await self.send_to_user(user_id, "game_access_changed", {})
                await self.send_to_user(user_id, "notification", {})


ws_manager = ConnectionManager()

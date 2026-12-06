from collections import defaultdict
from collections.abc import Callable

from fastapi import WebSocket
from starlette.websockets import WebSocketDisconnect


class ConnectionManager:
    """Single-process, account-scoped invalidation hints."""

    def __init__(self) -> None:
        self._connections: dict[int, dict[WebSocket, tuple[str, Callable[[], bool]]]] = defaultdict(dict)

    async def connect(self, user_id: int, websocket: WebSocket, digest: str, valid: Callable[[], bool]) -> None:
        await websocket.accept()
        self._connections[user_id][websocket] = (digest, valid)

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
        for socket, (session, _) in list(self._connections.get(user_id, {}).items()):
            if session == digest:
                await self.close(user_id, socket)

    async def close_invalid(self, user_id: int) -> None:
        for socket, (_, valid) in list(self._connections.get(user_id, {}).items()):
            if not valid():
                await self.close(user_id, socket)

    async def send_to_user(self, user_id: int, event_type: str, payload: dict) -> None:
        for socket, (_, valid) in list(self._connections.get(user_id, {}).items()):
            if not valid():
                await self.close(user_id, socket)
                continue
            try:
                await socket.send_json({"type": event_type, "payload": payload})
            except (RuntimeError, WebSocketDisconnect):
                self.disconnect(user_id, socket)

    async def revoke_game_views(self, user_ids) -> None:
        for user_id in user_ids:
            if user_id in self._connections:
                await self.send_to_user(user_id, "game_access_changed", {})
                await self.send_to_user(user_id, "notification", {})


ws_manager = ConnectionManager()

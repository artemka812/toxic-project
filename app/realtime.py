import asyncio
from contextlib import closing
from dataclasses import dataclass, field
import logging

from fastapi import WebSocket
from starlette.concurrency import run_in_threadpool

from app.database import connect
from app.utils import utc_now

logger = logging.getLogger(__name__)


@dataclass
class Client:
    websocket: WebSocket
    token: str
    user_id: int
    send_lock: asyncio.Lock = field(default_factory=asyncio.Lock)


class ConnectionManager:
    """Соединения одного процесса. Отдельная блокировка защищает отправку в сокет."""

    def __init__(self, database_path=None):
        self.clients: dict[WebSocket, Client] = {}
        self.database_path = database_path

    @property
    def online(self):
        return len({client.user_id for client in self.clients.values()})

    async def send(self, client: Client, payload: dict) -> bool:
        try:
            async with client.send_lock:
                if client.websocket not in self.clients:
                    return False
                await asyncio.wait_for(client.websocket.send_json(payload), timeout=0.75)
            return True
        except Exception:
            self.clients.pop(client.websocket, None)
            try:
                await asyncio.wait_for(client.websocket.close(code=1013), timeout=0.25)
            except Exception:
                pass
            return False

    async def connect(self, websocket: WebSocket, token: str, user_id: int):
        await websocket.accept()
        client = Client(websocket, token, user_id)
        self.clients[websocket] = client
        await self.send(client, {"type": "ready", "online": self.online})
        await self.broadcast_presence()

    async def disconnect(self, websocket: WebSocket):
        removed = self.clients.pop(websocket, None)
        if removed:
            await self.broadcast_presence()

    async def broadcast(self, message: dict):
        await self._broadcast({"type": "message", "message": message})

    async def broadcast_presence(self):
        await self._broadcast({"type": "presence", "online": self.online})

    async def _broadcast(self, payload: dict):
        clients = list(self.clients.values())
        if self.database_path is not None and clients:
            tokens = tuple({client.token for client in clients})
            try:
                active = await run_in_threadpool(self._active_sessions, tokens)
            except Exception:
                # Публикация уже сохранена. Сбой проверки получателей должен
                # прекратить доставку, не превращая успешный HTTP-ответ в 500.
                logger.warning("Рассылка отменена: не удалось проверить сеансы получателей", exc_info=True)
                active = set()
            expired = [client for client in clients if (client.token, client.user_id) not in active]
            await asyncio.gather(*(self._close_expired(client) for client in expired))
            clients = [client for client in clients if (client.token, client.user_id) in active]
        if payload.get("type") == "presence":
            payload = {**payload, "online": self.online}
        await asyncio.gather(*(self.send(client, payload) for client in clients))

    def _active_sessions(self, tokens) -> set[tuple[str, int]]:
        placeholders = ",".join("?" for _ in tokens)
        with closing(connect(self.database_path)) as conn:
            rows = conn.execute(
                "SELECT s.token, s.user_id FROM sessions s JOIN users u ON u.id = s.user_id "
                "WHERE s.expires_at > ? AND s.token IN (" + placeholders + ")",
                (utc_now(), *tokens),
            ).fetchall()
        return {(row["token"], row["user_id"]) for row in rows}

    async def _close_expired(self, client: Client):
        self.clients.pop(client.websocket, None)
        try:
            async with client.send_lock:
                await asyncio.wait_for(
                    client.websocket.close(code=1008, reason="Сеанс завершён"), timeout=0.25
                )
        except Exception:
            pass

    async def close_session(self, token: str):
        for client in list(self.clients.values()):
            if client.token == token:
                self.clients.pop(client.websocket, None)
                try:
                    async with client.send_lock:
                        await asyncio.wait_for(
                            client.websocket.close(code=1008, reason="Сеанс завершён"), timeout=0.25
                        )
                except Exception:
                    pass
        await self.broadcast_presence()

    async def close_all(self):
        for client in list(self.clients.values()):
            try:
                await asyncio.wait_for(client.websocket.close(code=1001), timeout=0.25)
            except Exception:
                pass
        self.clients.clear()

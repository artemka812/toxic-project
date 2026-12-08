import asyncio
from dataclasses import dataclass, field

from fastapi import WebSocket


@dataclass
class Client:
    websocket: WebSocket
    token: str
    user_id: int
    send_lock: asyncio.Lock = field(default_factory=asyncio.Lock)


class ConnectionManager:
    """Соединения одного процесса. Отдельная блокировка защищает отправку в сокет."""

    def __init__(self):
        self.clients: dict[WebSocket, Client] = {}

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
        await asyncio.gather(*(self.send(client, payload) for client in list(self.clients.values())))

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

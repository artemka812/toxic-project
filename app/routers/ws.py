import asyncio
import json
from contextlib import closing

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from starlette.concurrency import run_in_threadpool

from app.database import connect
from app.dependencies import SESSION_COOKIE
from app.errors import AuthError
from app.security import same_origin
from app.services.auth_service import authorize

router = APIRouter()


def _authorize(database_path, token):
    with closing(connect(database_path)) as conn:
        return dict(authorize(conn, token))


@router.websocket("/ws")
async def socket(websocket: WebSocket):
    if not same_origin(websocket.scope, websocket.headers.get("origin")):
        await websocket.close(code=1008)
        return
    token = websocket.cookies.get(SESSION_COOKIE)
    try:
        user = await run_in_threadpool(_authorize, websocket.app.state.database_path, token)
    except AuthError:
        await websocket.close(code=1008)
        return
    hub = websocket.app.state.hub
    await hub.connect(websocket, token, user["id"])
    try:
        while True:
            try:
                text = await asyncio.wait_for(websocket.receive_text(), timeout=20)
            except asyncio.TimeoutError:
                text = None
            await run_in_threadpool(_authorize, websocket.app.state.database_path, token)
            ping = text == "ping"
            if text and not ping:
                try:
                    payload = json.loads(text)
                    ping = isinstance(payload, dict) and payload.get("type") == "ping"
                except (ValueError, TypeError):
                    pass
            if ping:
                client = hub.clients.get(websocket)
                if client:
                    await hub.send(client, {"type": "pong"})
    except AuthError:
        try:
            await websocket.close(code=1008, reason="Сеанс завершён")
        except Exception:
            pass
    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:
        await hub.disconnect(websocket)

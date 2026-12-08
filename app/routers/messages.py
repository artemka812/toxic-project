from fastapi import APIRouter, Depends, Query, Request
from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse

from app.dependencies import get_conn, get_current_user
from app.repositories import messages as messages_repo
from app.schemas import MessageIn
from app.services import message_service

router = APIRouter(prefix="/api/messages", tags=["Сообщения"])


@router.get("")
def history(limit: int = Query(50, ge=1, le=200), user=Depends(get_current_user),
            conn=Depends(get_conn)):
    return {"items": messages_repo.last_messages(conn, limit)}


@router.post("", status_code=201)
async def send_message(body: MessageIn, request: Request,
                       user=Depends(get_current_user), conn=Depends(get_conn)):
    outcome = await run_in_threadpool(message_service.send_message, conn, user["id"], body.text)
    if outcome.decision == "BLOCK":
        return JSONResponse(status_code=422, content={
            "status": "BLOCK",
            "warning": "Сообщение содержит недопустимые выражения. Измените текст и отправьте снова.",
        })
    await request.app.state.hub.broadcast(outcome.message)
    return {"status": outcome.decision, "message": outcome.message}

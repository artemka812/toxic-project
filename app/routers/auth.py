from fastapi import APIRouter, Depends, Request, Response
from starlette.concurrency import run_in_threadpool

from app.config import SESSION_TTL_HOURS
from app.dependencies import SESSION_COOKIE, get_conn, get_current_user, public_user
from app.repositories import sessions as sessions_repo
from app.repositories import users as users_repo
from app.schemas import LoginIn, RegisterIn
from app.services import auth_service

router = APIRouter(prefix="/api/auth", tags=["Авторизация"])


@router.post("/register", status_code=201)
def register(body: RegisterIn, conn=Depends(get_conn)):
    user_id = auth_service.register_user(conn, body.username, body.password, body.confirm)
    return {"user": public_user(users_repo.get_by_id(conn, user_id))}


@router.post("/login")
async def login(body: LoginIn, request: Request, response: Response, conn=Depends(get_conn)):
    token, _ = await run_in_threadpool(auth_service.login, conn, body.username, body.password)
    previous = request.cookies.get(SESSION_COOKIE)
    if previous:
        await run_in_threadpool(sessions_repo.delete_session, conn, previous)
        await request.app.state.hub.close_session(previous)
    response.set_cookie(
        SESSION_COOKIE, token, max_age=SESSION_TTL_HOURS * 3600,
        httponly=True, samesite="lax", secure=request.url.scheme == "https", path="/",
    )
    user = await run_in_threadpool(auth_service.authorize, conn, token)
    return {"user": public_user(user)}


@router.get("/me")
def me(user=Depends(get_current_user)):
    return {"user": public_user(user)}


@router.post("/logout")
async def logout(request: Request, response: Response,
                 user=Depends(get_current_user), conn=Depends(get_conn)):
    token = request.cookies.get(SESSION_COOKIE)
    await run_in_threadpool(sessions_repo.delete_session, conn, token)
    await request.app.state.hub.close_session(token)
    response.delete_cookie(SESSION_COOKIE, path="/")
    return {"status": "ok"}

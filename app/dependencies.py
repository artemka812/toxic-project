from fastapi import Depends, Request

from app.database import connect
from app.errors import PermissionDenied
from app.services.auth_service import authorize

SESSION_COOKIE = "session"


def get_conn(request: Request):
    conn = connect(request.app.state.database_path)
    try:
        yield conn
    finally:
        conn.close()


def get_current_user(request: Request, conn=Depends(get_conn)):
    return authorize(conn, request.cookies.get(SESSION_COOKIE))


def require_moderator(user=Depends(get_current_user)):
    if user["role"] != "moderator":
        raise PermissionDenied("Доступ разрешён только модератору")
    return user


def public_user(user) -> dict:
    return {key: user[key] for key in ("id", "username", "role")}

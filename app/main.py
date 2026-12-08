import logging
import os
import sqlite3
from contextlib import asynccontextmanager, closing
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.config import BASE_DIR, DB_PATH
from app.database import connect, init_db
from app.errors import AIModerationUnavailable, AuthError, InputError, PermissionDenied, SendError
from app.filter.matcher import prepare_patterns
from app.realtime import ConnectionManager
from app.repositories.rules import get_active_rules
from app.routers import auth, messages, moderation, ws
from app.security import RequestSafetyMiddleware
from scripts.seed_rules import seed_rules

logger = logging.getLogger(__name__)


def create_app(database_path=None) -> FastAPI:
    db_path = Path(database_path or os.environ.get("TOXIC_CHAT_DB", DB_PATH)).resolve()

    @asynccontextmanager
    async def lifespan(application):
        db_path.parent.mkdir(parents=True, exist_ok=True)
        with closing(connect(db_path)) as conn:
            init_db(conn)
            seed_rules(conn)
            active_rules = get_active_rules(conn)
        await run_in_threadpool(prepare_patterns, active_rules)
        yield
        await application.state.hub.close_all()

    application = FastAPI(
        title="Тихо — чат с фильтрацией токсичного контента",
        description="Локальный общий чат, словарные правила и журнал модерации.",
        version="1.0.0", lifespan=lifespan,
    )
    application.state.database_path = db_path
    application.state.hub = ConnectionManager(db_path)
    application.add_middleware(RequestSafetyMiddleware)

    @application.exception_handler(InputError)
    async def invalid_input(request, exc):
        return JSONResponse({"detail": str(exc)}, status_code=400)

    @application.exception_handler(AuthError)
    async def unauthorized(request, exc):
        return JSONResponse({"detail": str(exc)}, status_code=401)

    @application.exception_handler(PermissionDenied)
    async def forbidden(request, exc):
        return JSONResponse({"detail": str(exc)}, status_code=403)

    @application.exception_handler(SendError)
    async def send_failed(request, exc):
        logger.warning("Ошибка обработки сообщения", exc_info=exc)
        return JSONResponse({"detail": "Не удалось отправить сообщение. Попробуйте ещё раз."}, status_code=500)

    @application.exception_handler(AIModerationUnavailable)
    async def ai_unavailable(request, exc):
        logger.warning("Проверка OpenAI недоступна: %s", exc.code)
        return JSONResponse({"detail": "Не удалось проверить сообщение через ИИ. Попробуйте позже."}, status_code=503)

    @application.exception_handler(RequestValidationError)
    async def validation_failed(request, exc):
        return JSONResponse({"detail": "Проверьте поля запроса и их формат"}, status_code=400)

    @application.exception_handler(StarletteHTTPException)
    async def http_failed(request, exc):
        messages = {404: "Страница или ресурс не найден", 405: "Метод запроса не поддерживается"}
        detail = messages.get(exc.status_code, "Ошибка запроса") if exc.detail in ("Not Found", "Method Not Allowed") else exc.detail
        return JSONResponse({"detail": detail}, status_code=exc.status_code, headers=exc.headers)

    @application.exception_handler(sqlite3.Error)
    async def database_failed(request, exc):
        logger.error("Ошибка базы данных", exc_info=exc)
        return JSONResponse({"detail": "Хранилище временно недоступно. Попробуйте ещё раз."}, status_code=500)

    @application.middleware("http")
    async def response_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "same-origin"
        response.headers["X-Frame-Options"] = "DENY"
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    application.include_router(auth.router)
    application.include_router(messages.router)
    application.include_router(moderation.router)
    application.include_router(ws.router)

    @application.get("/api/health", tags=["Система"])
    def health():
        return {"status": "ok"}

    @application.get("/api/filter-status", tags=["Система"])
    def filter_status():
        from app.services.ai_moderation import settings
        return {"ai_enabled": settings()[0]}

    static_path = BASE_DIR / "static"
    static_path.mkdir(exist_ok=True)
    application.mount("/static", StaticFiles(directory=static_path), name="static")

    def page():
        return FileResponse(static_path / "index.html", headers={"Cache-Control": "no-cache"})

    for route in ("/", "/login", "/register", "/chat", "/moderation", "/rules"):
        application.add_api_route(route, page, methods=["GET"], include_in_schema=False)
    return application


app = create_app()

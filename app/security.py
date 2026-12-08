from urllib.parse import urlsplit

from starlette.responses import JSONResponse

MAX_REQUEST_BYTES = 16 * 1024


def same_origin(scope, origin: str | None) -> bool:
    """Браузерные запросы принимаются только с того же адреса приложения."""
    if origin is None:
        return True  # CLI-клиенты и TestClient не обязаны отправлять Origin.
    headers = dict(scope["headers"])
    host = headers.get(b"host", b"").decode("latin-1").lower()
    scheme = "https" if scope["scheme"] in ("https", "wss") else "http"
    try:
        parsed = urlsplit(origin)
        return (
            parsed.scheme == scheme
            and parsed.netloc.lower() == host
            and not parsed.username
            and not parsed.password
            and parsed.path in ("", "/")
            and not parsed.query
            and not parsed.fragment
        )
    except ValueError:
        return False


class RequestSafetyMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = dict(scope["headers"])
        if scope["method"] in ("POST", "PUT", "PATCH", "DELETE"):
            origin = headers.get(b"origin")
            if not same_origin(scope, origin.decode("latin-1") if origin else None):
                await JSONResponse(
                    {"detail": "Запрос с другого сайта отклонён"}, status_code=403
                )(scope, receive, send)
                return
            chunks, size = [], 0
            while True:
                message = await receive()
                if message["type"] == "http.disconnect":
                    return
                size += len(message.get("body", b""))
                if size > MAX_REQUEST_BYTES:
                    await JSONResponse(
                        {"detail": "Размер запроса превышает 16 КБ"}, status_code=413
                    )(scope, receive, send)
                    return
                chunks.append(message)
                if not message.get("more_body", False):
                    break
            iterator = iter(chunks)

            async def buffered_receive():
                try:
                    return next(iterator)
                except StopIteration:
                    return await receive()

            await self.app(scope, buffered_receive, send)
        else:
            await self.app(scope, receive, send)

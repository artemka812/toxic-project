class InputError(Exception):
    """Некорректные входные данные (HTTP 400)."""


class SendError(Exception):
    """Сбой проверки или сохранения сообщения (HTTP 500)."""


class AIModerationUnavailable(SendError):
    """Проверка через API не завершена; код не содержит секретов или текста."""

    def __init__(self, code):
        self.code = code
        super().__init__("Проверка через OpenAI временно недоступна")


class AuthError(Exception):
    """Нет действующего сеанса или неверные учётные данные (HTTP 401)."""


class PermissionDenied(Exception):
    """Роль пользователя не позволяет выполнить запрос (HTTP 403)."""

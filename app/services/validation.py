from app.config import MIN_MESSAGE_LEN, MAX_MESSAGE_LEN
from app.errors import InputError


def validate_message(text) -> str:
    """Проверяет тип и длину; возвращает исходную строку без изменений."""
    if not isinstance(text, str):
        raise InputError("Сообщение должно быть строкой")
    try:
        text.encode("utf-8")
    except UnicodeError:
        raise InputError("Сообщение содержит некорректные символы")
    length = len(text.strip())
    if length < MIN_MESSAGE_LEN:
        raise InputError("Сообщение не может быть пустым")
    if length > MAX_MESSAGE_LEN:
        raise InputError(f"Сообщение длиннее {MAX_MESSAGE_LEN} символов")
    return text

import hashlib
import hmac
import os
import re
import secrets
import sqlite3
from datetime import datetime, timedelta, timezone

from app.config import SESSION_TTL_HOURS
from app.errors import AuthError, InputError, PermissionDenied
from app.repositories import sessions as sessions_repo
from app.repositories import users as users_repo
from app.utils import utc_now

_SCRYPT = dict(n=2**14, r=8, p=1, dklen=32)


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.scrypt(password.encode("utf-8"), salt=salt, **_SCRYPT)
    return f"scrypt${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, salt_hex, digest_hex = stored.split("$")
        if scheme != "scrypt":
            return False
        salt, expected = bytes.fromhex(salt_hex), bytes.fromhex(digest_hex)
    except ValueError:
        return False
    try:
        digest = hashlib.scrypt(password.encode("utf-8"), salt=salt, **_SCRYPT)
    except UnicodeError:
        return False
    return hmac.compare_digest(digest, expected)


_DUMMY_HASH = hash_password("dummy-password")


def register_user(conn, username, password, confirm, role="member") -> int:
    if not isinstance(username, str) or not re.fullmatch(r"[A-Za-z0-9_]{3,20}", username):
        raise InputError("Имя: 3–20 символов, латиница, цифры, «_»")
    if not isinstance(password, str) or len(password) < 6:
        raise InputError("Пароль должен содержать не менее 6 символов")
    if len(password) > 128:
        raise InputError("Пароль должен содержать не более 128 символов")
    try:
        password.encode("utf-8")
    except UnicodeError:
        raise InputError("Пароль содержит некорректные символы")
    if password != confirm:
        raise InputError("Пароль и подтверждение не совпадают")
    try:
        return users_repo.create_user(conn, username, hash_password(password), role)
    except sqlite3.IntegrityError:
        conn.rollback()
        raise InputError("Имя пользователя уже занято")


def login(conn, username, password) -> tuple[str, str]:
    """Возвращает (токен сеанса, роль) или бросает AuthError."""
    if not isinstance(username, str) or not isinstance(password, str):
        raise InputError("Имя пользователя и пароль должны быть строками")
    if len(username) > 20 or len(password) > 128:
        raise AuthError("Неверное имя пользователя или пароль")
    try:
        username.encode("utf-8")
    except UnicodeError:
        raise InputError("Имя пользователя содержит некорректные символы")
    user = users_repo.find_by_username(conn, username.strip())
    if user is None:
        verify_password(password or "", _DUMMY_HASH)  # выравнивание времени
        raise AuthError("Неверное имя пользователя или пароль")
    if not verify_password(password or "", user["password_hash"]):
        raise AuthError("Неверное имя пользователя или пароль")

    token = secrets.token_urlsafe(32)
    now = datetime.now(timezone.utc)
    expires = now + timedelta(hours=SESSION_TTL_HOURS)
    sessions_repo.create_session(
        conn, token, user["id"],
        now.isoformat(timespec="seconds"),
        expires.isoformat(timespec="seconds"),
    )
    return token, user["role"]


def authorize(conn, token, required_role=None):
    """Пользователь по токену сеанса; при необходимости проверяет роль."""
    if not token:
        raise AuthError("Требуется вход в систему")
    session = sessions_repo.find_valid_session(conn, token, utc_now())
    if session is None:
        raise AuthError("Сеанс не найден или истёк")
    user = users_repo.get_by_id(conn, session["user_id"])
    if user is None:
        raise AuthError("Пользователь не найден")
    if required_role is not None and user["role"] != required_role:
        raise PermissionDenied("Недостаточно прав для этого действия")
    return user

"""Создание отдельной учётной записи модератора с локальным вводом пароля."""

import argparse
import getpass
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import DB_PATH
from app.database import connect, init_db
from app.errors import InputError
from app.repositories.users import find_by_username
from app.services.auth_service import register_user


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--username", help="Имя нового модератора")
    parser.add_argument("--database", type=Path, default=DB_PATH)
    args = parser.parse_args()
    username = args.username or input("Имя модератора (3–20 символов, латиница, цифры, _): ")
    args.database.parent.mkdir(parents=True, exist_ok=True)
    conn = connect(args.database)
    try:
        init_db(conn)
        if find_by_username(conn, username):
            print("Это имя уже занято. Выберите новое имя; существующий аккаунт не изменён.")
            return 1
        password = getpass.getpass("Пароль (не менее 6 символов): ")
        confirm = getpass.getpass("Повторите пароль: ")
        try:
            register_user(conn, username, password, confirm, role="moderator")
        except InputError as exc:
            print(str(exc))
            return 1
        print(f"Модератор {username} создан. Войдите с ним через обычную форму входа.")
        return 0
    finally:
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())

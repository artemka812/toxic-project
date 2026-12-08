"""Установка встроенного словаря без изменения правил модератора."""

import argparse
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import DB_PATH
from app.database import connect, init_db
from app.default_rules import DEFAULT_RULES, phrase_key


def seed_rules(conn) -> int:
    """Добавить только ещё не установленные фразы и зафиксировать установку.

    Ledger хранит исходный ключ правила отдельно от редактируемой таблицы
    rules. Поэтому переименование или отключение установленного правила
    не приводит к повторному появлению исходной фразы при перезапуске.
    """
    added = 0
    with conn:
        if not conn.in_transaction:
            conn.execute("BEGIN IMMEDIATE")
        conn.execute("CREATE TABLE IF NOT EXISTS seeded_rules (phrase TEXT PRIMARY KEY)")
        existing = {phrase_key(row["phrase"]) for row in conn.execute("SELECT phrase FROM rules")}
        installed = {row["phrase"] for row in conn.execute("SELECT phrase FROM seeded_rules")}
        for phrase, category, action in DEFAULT_RULES:
            key = phrase_key(phrase)
            if key in installed:
                continue
            if key not in existing:
                conn.execute(
                    "INSERT INTO rules (phrase, category, action, is_active) VALUES (?, ?, ?, 1)",
                    (phrase, category, action),
                )
                existing.add(key)
                added += 1
            conn.execute("INSERT INTO seeded_rules (phrase) VALUES (?)", (key,))
            installed.add(key)
    return added


# Короткое имя для программного вызова; старые импорты seed_rules сохранены.
seed = seed_rules


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, default=DB_PATH)
    args = parser.parse_args()
    args.database.parent.mkdir(parents=True, exist_ok=True)
    conn = connect(args.database)
    try:
        init_db(conn)
        print(f"Добавлено правил: {seed_rules(conn)}. Существующие правила сохранены.")
    finally:
        conn.close()


if __name__ == "__main__":
    main()

import re

from app.config import MAX_PAGE_SIZE
from app.errors import InputError
from app.repositories import events as events_repo
from app.repositories import rules as rules_repo

VALID_STATUSES = ("MASK", "BLOCK")


def get_journal(conn, status=None, limit=50, offset=0) -> dict:
    """Страница журнала срабатываний с необязательным фильтром по статусу."""
    if status is not None and status not in VALID_STATUSES:
        raise InputError("Неизвестный статус: допустимы MASK и BLOCK")
    limit = max(1, min(int(limit), MAX_PAGE_SIZE))
    offset = max(0, int(offset))
    items, total = events_repo.select_events(conn, status, limit, offset)
    return {"items": items, "total": total, "limit": limit, "offset": offset}


def validate_rule(phrase, category, action, is_active=True) -> tuple:
    if not isinstance(phrase, str) or not 1 <= len(phrase.strip()) <= 200:
        raise InputError("Фраза правила: от 1 до 200 символов")
    if re.search(r"\w", phrase) is None:
        raise InputError("Фраза правила должна содержать слово")
    if not isinstance(category, str) or not 1 <= len(category.strip()) <= 60:
        raise InputError("Категория: от 1 до 60 символов")
    try:
        phrase.encode("utf-8")
        category.encode("utf-8")
    except UnicodeError:
        raise InputError("Правило содержит некорректные символы")
    if action not in VALID_STATUSES:
        raise InputError("Действие правила: MASK или BLOCK")
    if not isinstance(is_active, bool):
        raise InputError("Активность правила должна быть логическим значением")
    return phrase.strip(), category.strip(), action, is_active


def create_rule(conn, phrase, category, action, is_active=True) -> dict:
    values = validate_rule(phrase, category, action, is_active)
    rule_id = rules_repo.add_rule(conn, *values)
    return rules_repo.get_rule(conn, rule_id)


def edit_rule(conn, rule_id, phrase, category, action, is_active=True):
    values = validate_rule(phrase, category, action, is_active)
    if rules_repo.get_rule(conn, rule_id) is None:
        return None
    rules_repo.update_rule(conn, rule_id, *values)
    return rules_repo.get_rule(conn, rule_id)

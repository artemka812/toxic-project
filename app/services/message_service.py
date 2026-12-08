import sqlite3

from app.errors import AIModerationUnavailable, SendError
from app.filter import check_message
from app.models import SendOutcome
from app.repositories import events as events_repo
from app.repositories import messages as messages_repo
from app.repositories import rules as rules_repo
from app.services.validation import validate_message
from app.services.ai_moderation import review


def send_message(conn, user_id, raw_text) -> SendOutcome:
    text = validate_message(raw_text)               # InputError при ошибке
    try:
        rules = rules_repo.get_active_rules(conn)   # правила на момент запроса
        result = check_message(text, rules)
        result = review(text, result, rules)
    except AIModerationUnavailable:
        raise
    except Exception as exc:
        raise SendError("Не удалось проверить сообщение") from exc

    try:
        if result.decision == "BLOCK":
            with conn:                              # только журнал
                events_repo.add_events(conn, user_id, result)
            return SendOutcome("BLOCK", None)

        with conn:                                  # одна транзакция
            message_id = messages_repo.add_message(
                conn, user_id, result.text, result.decision == "MASK"
            )
            if result.decision == "MASK":
                events_repo.add_events(conn, user_id, result)
            message = messages_repo.get_message(conn, message_id)
        return SendOutcome(result.decision, message)
    except sqlite3.Error as exc:
        raise SendError("Не удалось сохранить сообщение") from exc

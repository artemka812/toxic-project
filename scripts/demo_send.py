from demo_setup import *
from app.errors import InputError, SendError
from app.repositories import rules as rules_repo
from app.services import message_service

conn = make_db()
alice = 1
tests = ["Привет, начинаем в 16:00?", "Это ДУРАЦКИЙ вариант.",
         "Дурацкий ответ. Проваливай отсюда!", "   "]
for text in tests:
    try:
        out = message_service.send_message(conn, alice, text)
        shown = out.message["text"] if out.message else "— (в ленту не попадает)"
        print(f"{text!r:<40} -> {out.decision:<5} {shown}")
    except InputError as exc:
        print(f"{text!r:<40} -> ошибка ввода: {exc}")

def broken(_conn):
    raise RuntimeError("хранилище правил недоступно")
original = rules_repo.get_active_rules
message_service.rules_repo.get_active_rules = broken
try:
    message_service.send_message(conn, alice, "Привет!")
except SendError as exc:
    print(f"{'Привет! (сбой фильтра)':<40} -> ошибка отправки: {exc}")
message_service.rules_repo.get_active_rules = original

print("\nТаблица messages:")
for r in conn.execute("SELECT id, user_id, text, is_filtered FROM messages"):
    print("  ", tuple(r))
print("Таблица moderation_events:")
for r in conn.execute("SELECT id, user_id, rule_id, category, result FROM moderation_events"):
    print("  ", tuple(r))

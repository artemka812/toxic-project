from demo_setup import *
from app.filter import check_message
from app.models import Rule
from app.repositories import rules as rules_repo

conn = make_db()
base = rules_repo.get_active_rules(conn)
extra = Rule(4, "бот", "тест", "MASK")
cases = [
    ("Привет, начинаем в 16:00?", base),
    ("Это ДУРАЦКИЙ вариант.", base),
    ("Это глупый   бот!", base + [extra]),
    ("Дурацкий ответ. Проваливай отсюда!", base),
    ("Проваливай отсюда!", []),
]
for text, rules in cases:
    r = check_message(text, rules)
    ids = [t.rule_id for t in r.triggered]
    print(f"Вход:     {text!r}   (правил: {len(rules)})")
    print(f"Решение:  {r.decision}   Текст: {r.text!r}   Сработали: {ids}")
    print()

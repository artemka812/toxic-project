from demo_setup import *
from app.filter.matcher import find_matches
from app.filter.normalizer import normalize
from app.models import Rule

rules = [Rule(1, "дурацкий", "оскорбление", "MASK"),
         Rule(2, "глупый бот", "оскорбление", "MASK"),
         Rule(3, "бот", "оскорбление", "MASK"),
         Rule(4, "пришел", "тест", "MASK")]
for text in ["Это ДУРАЦКИЙ вариант.", "Это глупый   бот!", "Перед нами робот.", "Пришёл."]:
    print(f"Текст:        {text!r}")
    print(f"normalize():  {normalize(text)!r}")
    found = find_matches(text, rules)
    if not found:
        print("Совпадения:   нет")
    for m in found:
        print(f"Совпадение:   правило {m.rule_id}, [{m.start}:{m.end}] -> {text[m.start:m.end]!r}")
    print()

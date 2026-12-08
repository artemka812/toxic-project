from app.config import MASK_TOKEN
from app.filter.matcher import find_matches
from app.models import FilterResult, TriggeredRule


def merge_ranges(matches) -> list[list[int]]:
    """Объединяет пересекающиеся диапазоны совпадений."""
    ranges = sorted((m.start, m.end) for m in matches)
    merged: list[list[int]] = []
    for start, end in ranges:
        if merged and start < merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    return merged


def mask_text(text: str, matches) -> str:
    """Заменяет фрагменты на «***», двигаясь от конца строки к началу."""
    result = text
    for start, end in reversed(merge_ranges(matches)):
        result = result[:start] + MASK_TOKEN + result[end:]
    return result


def collect_triggered(matches, rules) -> list[TriggeredRule]:
    """Сработавшие правила без повторов, в порядке первого совпадения."""
    by_id = {rule.id: rule for rule in rules}
    triggered, seen = [], set()
    for match in matches:
        if match.rule_id not in seen:
            seen.add(match.rule_id)
            rule = by_id[match.rule_id]
            triggered.append(TriggeredRule(rule.id, rule.category, rule.action))
    return triggered


def check_message(text: str, rules) -> FilterResult:
    """Главная функция модуля: возвращает решение ALLOW, MASK или BLOCK."""
    if not rules:
        return FilterResult("ALLOW", text)
    matches = find_matches(text, rules)
    if not matches:
        return FilterResult("ALLOW", text)

    triggered = collect_triggered(matches, rules)
    if any(item.action == "BLOCK" for item in triggered):
        return FilterResult("BLOCK", None, triggered)
    return FilterResult("MASK", mask_text(text, matches), triggered)

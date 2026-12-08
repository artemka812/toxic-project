from app.filter.normalizer import (
    build_evasion_pattern, build_pattern, normalize, normalize_with_positions,
)
from app.models import Match


def prepare_patterns(rules) -> None:
    """Подготавливает кэш словаря до приёма первых сообщений."""
    for rule in rules:
        if rule.is_active:
            build_pattern(rule.phrase)
            build_evasion_pattern(rule.phrase)


def find_matches(text: str, rules) -> list[Match]:
    """Совпадения активных правил с позициями в исходной строке."""
    normalized = normalize(text)
    searchable, positions = normalize_with_positions(text)
    matches = []
    for rule in rules:
        if not rule.is_active:
            continue
        pattern = build_pattern(rule.phrase)
        if pattern is None:
            continue
        ranges = set()
        for candidate, candidate_text, mapped in (
            (pattern, normalized, False),
            (build_evasion_pattern(rule.phrase), searchable, True),
        ):
            if candidate is None:
                continue
            position = 0
            while (found := candidate.search(candidate_text, position)) is not None:
                start, end = found.span()
                if mapped:
                    start, end = positions[start][0], positions[end - 1][1]
                ranges.add((start, end))
                # Фразы «а а» в «а а а» перекрываются: учитываем обе.
                position = found.start() + 1
        matches.extend(Match(rule.id, start, end) for start, end in sorted(ranges))
    return matches

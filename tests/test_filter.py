import pytest

from app.errors import InputError
from app.filter import check_message
from app.models import Rule
from app.services.validation import validate_message


BASE = [
    Rule(1, "дурацкий", "оскорбление", "MASK"),
    Rule(2, "глупый бот", "оскорбление", "MASK"),
    Rule(3, "проваливай отсюда", "угроза", "BLOCK"),
]


@pytest.mark.parametrize("text,decision,expected", [
    ("Привет, начинаем в 16:00?", "ALLOW", "Привет, начинаем в 16:00?"),
    ("Это ДУРАЦКИЙ вариант.", "MASK", "Это *** вариант."),
    ("Это глупый   бот!", "MASK", "Это ***!"),
    ("Глупый\n\tбот", "MASK", "***"),
    ("Дурацкий ответ. Проваливай отсюда!", "BLOCK", None),
    ("  привет  ", "ALLOW", "  привет  "),
])
def test_documented_filter_scenarios(text, decision, expected):
    result = check_message(text, BASE)
    assert (result.decision, result.text) == (decision, expected)


@pytest.mark.parametrize("text", ["работа", "робот", "ботик", "бот_1", "1бот", "ботя"])
def test_matches_only_whole_words(text):
    assert check_message(text, [Rule(1, "бот", "test", "MASK")]).decision == "ALLOW"


def test_yo_equivalence_and_original_positions_after_unicode():
    result = check_message("İ: ПРИШЁЛ!", [Rule(1, "пришел", "test", "MASK")])
    assert result.text == "İ: ***!"


def test_overlapping_phrases_mask_once_and_report_every_rule_once():
    result = check_message("глупый бот, глупый бот!", BASE + [Rule(4, "бот", "test", "MASK")])
    assert result.text == "***, ***!"
    assert {rule.rule_id for rule in result.triggered} == {2, 4}
    assert len(result.triggered) == 2


def test_overlapping_occurrences_of_same_phrase_merge():
    result = check_message("а а а", [Rule(1, "а а", "test", "MASK")])
    assert result.text == "***"
    assert len(result.triggered) == 1


def test_literal_regex_characters_are_not_expressions():
    rules = [Rule(1, "a+b", "test", "MASK")]
    assert check_message("a+b", rules).text == "***"
    assert check_message("aaab", rules).decision == "ALLOW"


def test_empty_and_disabled_rules_allow_original():
    text = "Проваливай отсюда!"
    assert check_message(text, []).text == text
    assert check_message(text, [Rule(1, "проваливай отсюда", "test", "BLOCK", False)]).text == text


def test_block_reports_mask_and_block_matches():
    result = check_message("дурацкий, проваливай отсюда, дурацкий", BASE)
    assert result.decision == "BLOCK"
    assert result.text is None
    assert {rule.rule_id for rule in result.triggered} == {1, 3}


@pytest.mark.parametrize("text", ["a", "a" * 500, "  a  ", " \t" + "a" * 500 + "\n "])
def test_valid_length_is_trimmed_but_original_is_returned(text):
    assert validate_message(text) == text


@pytest.mark.parametrize("text", ["", " \t\n", "a" * 501, None, 123, [], True])
def test_invalid_message_rejected(text):
    with pytest.raises(InputError):
        validate_message(text)

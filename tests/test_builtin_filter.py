import pytest

from app.default_rules import DEFAULT_RULES
from app.filter import check_message
from app.models import Rule


@pytest.fixture(scope="module")
def dictionary():
    return [Rule(index, phrase, category, action) for index, (phrase, category, action) in enumerate(DEFAULT_RULES, 1)]


def test_catalog_is_substantial_and_unambiguous():
    assert len(DEFAULT_RULES) >= 300
    assert len({phrase.casefold() for phrase, _, _ in DEFAULT_RULES}) == len(DEFAULT_RULES)
    assert all(phrase.strip() and category.strip() and action in ("MASK", "BLOCK") for phrase, category, action in DEFAULT_RULES)


@pytest.mark.parametrize("word", [
    "СУКА", "cyкa", "с.у.к.а", "с у к а", "сууука", "бл9дь",
    "п1здец", "хyй", "xуu", "fuck", "f.u.c.k", "f*ck", "f u c k", "fuuuck",
    "суки", "сукой", "блядь", "блядский", "пиздец", "пиздой", "хуями", "ебать",
    "fucking", "fucked", "shit", "bullshit", "asshole",
    "су\u200bка", "ｆｕｃｋ", "suka", "blyad",
    "залупхуй", "zalupaHUY", "ЗАЛУПАААХУЙЙЙ", "pidar", "pidarazz", "kotakpas",
    "пидар", "пидараз", "p1dar", "p.i.d.a.r.a.zz", "котакпас", "kotakbas",
    "с" + "у" * 200 + "ка", "сук" + "а" * 100,
])
def test_profanity_and_obfuscation_masks_entire_original_span(dictionary, word):
    result = check_message(f"🙂 Начало: {word}! Конец 🌿", dictionary)
    assert result.decision == "MASK", (word, result)
    assert result.text == "🙂 Начало: ***! Конец 🌿", (word, result.text)


@pytest.mark.parametrize("text", [
    "я тебя убью", "я тебя зарежу", "Я ТЕБЯ УБЬЮ!",
])
def test_direct_threats_block(dictionary, text):
    result = check_message(text, dictionary)
    assert result.decision == "BLOCK"
    assert result.text is None


@pytest.mark.parametrize("text", [
    "страхуй", "подстрахуй", "страховка", "рубля", "корабля", "бляха", "бляшка",
    "учебник", "мебель", "хулиган", "скипидар", "команда", "Scunthorpe",
    "скипидарный", "Запах скипидара", "Корабль застрахуй.",
    "assessment", "class", "assistant", "Привет, начинаем в 16:00?",
    "мать", "твою", "her", "the book is on the table", "****", "а" * 500,
    "Check the oil dipstick.", "Check the oil dipsticks.",
    "Remove slag from the weld.", "Remove slags from the weld.", "The bullocks graze.",
])
def test_neutral_words_not_caught_as_substrings(dictionary, text):
    result = check_message(text, dictionary)
    assert result.decision == "ALLOW", (text, result)
    assert result.text == text


def test_multiple_obfuscated_matches_keep_original_spacing_and_emoji(dictionary):
    result = check_message("🌿 с.у.к.а,\n  f u c k 🙂", dictionary)
    assert result.decision == "MASK"
    assert result.text == "🌿 ***,\n  *** 🙂"


def test_threat_takes_priority_over_mask_and_keeps_all_triggered_rules(dictionary):
    result = check_message("сука, я тебя убью", dictionary)
    assert result.decision == "BLOCK" and result.text is None
    assert {rule.action for rule in result.triggered} == {"MASK", "BLOCK"}

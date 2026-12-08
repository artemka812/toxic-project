import re
import unicodedata
from functools import lru_cache


def normalize(text: str) -> str:
    """Нижний регистр и замена «ё» на «е» без изменения длины строки."""
    result = []
    for ch in text:
        low = ch.lower()
        if len(low) != 1:          # lower() изменил бы длину строки
            low = ch
        result.append("е" if low == "ё" else low)
    return "".join(result)


@lru_cache(maxsize=4096)
def build_pattern(phrase: str):
    """Регулярное выражение для фразы правила с границами слов."""
    words = normalize(phrase).split()
    if not words:
        return None
    body = r"\s+".join(re.escape(word) for word in words)
    return re.compile(r"(?<!\w)" + body + r"(?!\w)")


def normalize_with_positions(text: str) -> tuple[str, list[tuple[int, int]]]:
    """Unicode-нормализация для поиска с отображением в исходные позиции.

    Совместимые полноширинные символы приводятся к обычным. Невидимые
    разделители и комбинируемые акценты не позволяют обойти проверку.
    Сама публикуемая строка при этом не изменяется.
    """
    normalized, positions = [], []
    for index, char in enumerate(text):
        for part in unicodedata.normalize("NFKC", char).casefold():
            if unicodedata.category(part) in ("Cf", "Mn", "Me"):
                continue
            part = "е" if part == "ё" else part
            if part.isalpha() and len(normalized) >= 8 and normalized[-8:] == [part] * 8:
                # Неограниченное растягивание буквы не обходит ограниченный
                # regex. Последняя позиция охватывает весь исходный повтор.
                positions[-1] = (positions[-1][0], index + 1)
                continue
            normalized.append(part)
            positions.append((index, index + 1))
    return "".join(normalized), positions


# Ограниченные варианты букв вместо удаления всех пробелов/символов:
# это сохраняет границы слов и не находит «хуй» внутри «страхуй».
_RUSSIAN = {
    "а": "[аa@4]", "б": "[бb6]", "в": "[вvb8]", "г": "[гg]",
    "д": "[дd]", "е": "[еe]", "ж": "(?:ж|zh)", "з": "[зz3]",
    "и": "[иiі1u]", "й": "[йiyjuи]", "к": "[кkcq]", "л": "[лl]",
    "м": "[мm]", "н": "[нnh]", "о": "[оo0]", "п": "[пpn]",
    "р": "[рrp]", "с": "[сcs$]", "т": "[тt]", "у": "[уuy]",
    "ф": "(?:ф|f|ph)", "х": "(?:х|x|h|kh)", "ц": "(?:ц|c|ts)",
    "ч": "(?:ч|4|ch)", "ш": "(?:ш|sh)", "щ": "(?:щ|shch|sch)",
    "ъ": "ъ", "ы": "[ыyi]", "ь": "(?:ь|')", "э": "[эe]",
    "ю": "(?:ю|yu|ju|u)", "я": "(?:я|ya|ja|9)",
}
_ENGLISH = {
    "a": "[aа@4]", "b": "[bбв6]", "c": "[cс]", "d": "[dд]",
    "e": "[eе3]", "f": "[fф]", "g": "[gг6]", "h": "[hнх]",
    "i": "[iіи1!|]", "j": "[jй]", "k": "[kк]", "l": "[lл1|]",
    "m": "[mм]", "n": "[nнп]", "o": "[oо0]", "p": "[pрп]",
    "q": "q", "r": "[rр]", "s": "[sс$5]", "t": "[tт7]",
    "u": "[uу]", "v": "[vв]", "w": "w", "x": "[xх]",
    "y": "[yу]", "z": "[zз2]",
}
_GAP = r"[\s._*#·•\-‐‑–—]{0,4}"


def _evasion_word(word: str) -> str:
    alphabet = _RUSSIAN if re.search("[а-я]", word) else _ENGLISH
    letters = []
    for index, char in enumerate(word):
        variant = alphabet.get(char, re.escape(char))
        # Транслитерация часто опускает мягкий и твёрдый знаки.
        if char in "ьъ":
            letters.append(f"(?:{variant})?")
            continue
        literal = f"(?:{variant}){{1,8}}"
        if len(word) >= 3 and 0 < index < len(word) - 1:
            # Уже скрытая внутренняя буква: f*ck, с*ка. Первый и последний
            # символы остаются буквами, поэтому «****» не считается руганью.
            literal = f"(?:{literal}|[*#•])"
        letters.append(literal)
    return _GAP.join(letters)


@lru_cache(maxsize=4096)
def build_evasion_pattern(phrase: str):
    words = normalize(phrase).split()
    # Произвольные правила с пунктуацией остаются буквальным текстом:
    # например, a+b не превращается в выражение для aaab.
    if not words or not any(len(word) >= 3 for word in words):
        return None
    if not all(re.fullmatch(r"[а-яa-z]+", word) for word in words):
        return None
    body = r"\s+".join(_evasion_word(word) for word in words)
    return re.compile(r"(?<!\w)" + body + r"(?!\w)")

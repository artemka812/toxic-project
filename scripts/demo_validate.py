from demo_setup import *
from app.errors import InputError
from app.services.validation import validate_message

cases = [
    ("обычный текст", "  Привет, начинаем в 16:00?  "),
    ("только пробелы", "      "),
    ("1 символ", "a"),
    ("500 символов", "a" * 500),
    ("501 символ", "a" * 501),
    ("не строка", 12345),
]
for title, value in cases:
    shown = repr(value) if len(str(value)) < 40 else f"<{len(value)} симв.>"
    try:
        result = validate_message(value)
        print(f"[OK ] {title:<15} {shown:<32} -> принято, длина после strip = {len(result.strip())}")
    except InputError as exc:
        print(f"[ERR] {title:<15} {shown:<32} -> InputError: {exc}")

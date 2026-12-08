"""Один пробный запрос OpenAI без чтения аккаунтов и истории чата."""

import argparse
from pathlib import Path
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.errors import AIModerationUnavailable
from app.services.ai_moderation import _request, _validated_ranges, settings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--enable", action="store_true", help="Включить ИИ в локальном .env после успешной проверки")
    args = parser.parse_args()
    try:
        _, key, model = settings()
        if not key:
            raise AIModerationUnavailable("missing_key")
        text = "Привет, начинаем в 16:00?"
        result = _request(text, key, model)
        _validated_ranges(text, result)
        if result["decision"] != "ALLOW":
            raise AIModerationUnavailable("unexpected_decision")
        if args.enable:
            from app.services.ai_moderation import SETTINGS_FILE
            lines = SETTINGS_FILE.read_text(encoding="utf-8").splitlines() if SETTINGS_FILE.exists() else []
            lines = [line for line in lines if line.partition("=")[0].strip() != "TOXIC_CHAT_AI_ENABLED"]
            SETTINGS_FILE.write_text("\n".join([*lines, "TOXIC_CHAT_AI_ENABLED=1", ""]), encoding="utf-8")
        print("OpenAI: проверка пройдена." + (" ИИ-проверка включена." if args.enable else ""))
        return 0
    except AIModerationUnavailable as error:
        print("OpenAI недоступен: " + error.code + ". Ключ не выводится.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

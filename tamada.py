"""Запуск ИИ-тамады из консоли."""

import argparse
from pathlib import Path


def check_event(text):
    """Проверить, что описание праздника не пустое."""
    if not text.strip():
        raise ValueError("Описание события пустое.")
    return "Описание принято. Сборка сценария пока не подключена."


def main(argv=None):
    """Прочитать файл события и показать результат проверки."""
    parser = argparse.ArgumentParser(description="ИИ-тамада: стартовая версия.")
    parser.add_argument("--event", required=True, type=Path, help="Текст события в UTF-8")
    args = parser.parse_args(argv)
    try:
        text = args.event.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        parser.error("Не удалось прочитать файл события в кодировке UTF-8.")
    try:
        print(check_event(text))
    except ValueError as error:
        parser.error(str(error))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Стартовая точка входа для консольного приложения."""

import argparse
from pathlib import Path


def main(argv: list[str] | None = None) -> int:
    """Прочитать явно указанный файл события и проверить, что он не пуст."""
    parser = argparse.ArgumentParser(description="ИИ-тамада: стартовая версия.")
    parser.add_argument("--event", required=True, type=Path, help="Текст события в UTF-8")
    args = parser.parse_args(argv)
    try:
        event = args.event.read_text(encoding="utf-8").strip()
    except (OSError, UnicodeError):
        parser.error("Не удалось прочитать файл события в кодировке UTF-8.")
    if not event:
        parser.error("Описание события пустое.")
    print("Описание прочитано. Сборка сценария пока не реализована.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

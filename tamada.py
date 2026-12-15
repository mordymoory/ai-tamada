"""Консольный запуск ИИ-тамады."""

import argparse
from pathlib import Path
import sys
from uuid import uuid4

from event_analysis import analyze_event, check_event
from event_reporting import log_analysis


def main(argv=None):
    parser = argparse.ArgumentParser(description="ИИ-тамада: разбор описания праздника.")
    parser.add_argument("--event", required=True, type=Path, help="Описание в UTF-8")
    args = parser.parse_args(argv)
    try:
        text = args.event.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError):
        parser.error("Не удалось прочитать описание события в кодировке UTF-8.")
    try:
        result = analyze_event(text)
    except ValueError as error:
        parser.error(str(error))
    try:
        log_analysis(text, result, run_id=uuid4().hex)
    except OSError:
        print("Локальный журнал недоступен.", file=sys.stderr)
    print(result.message)
    if result.status == "ready" and result.constraints:
        print("Ограничения: " + "; ".join(result.constraints))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

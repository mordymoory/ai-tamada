"""Консольный запуск ИИ-тамады."""

import argparse
from pathlib import Path
import logging
import sys
from uuid import uuid4

import constants as const
import messages as msg
from event_analysis import analyze_event
from event_reporting import log_analysis


def main(argv=None):
    parser = argparse.ArgumentParser(description=msg.CLI_DESCRIPTION)
    parser.add_argument(const.EVENT_OPTION, required=True, type=Path, help=msg.EVENT_HELP_CLI)
    args = parser.parse_args(argv)
    try:
        text = args.event.read_text(encoding=const.INPUT_ENCODING)
    except (OSError, UnicodeError):
        parser.error(msg.EVENT_READ_ERROR)
    try:
        result = analyze_event(text)
    except OSError:
        parser.error(msg.CONFIG_READ_ERROR)
    except ValueError as error:
        parser.error(str(error))
    logging.basicConfig(level=logging.INFO, format=const.CLI_LOG_FORMAT, stream=sys.stdout)
    logger = logging.getLogger(__name__)
    try:
        log_analysis(text, result, run_id=uuid4().hex)
    except OSError:
        logger.warning(const.LOG_UNAVAILABLE)
    logger.info(result.message)
    if result.status == const.READY and result.constraints:
        logger.info(const.CONSTRAINTS_LABEL + const.CONSTRAINT_SEPARATOR.join(result.constraints))
    return const.EXIT_SUCCESS


if __name__ == const.MAIN_MODULE:
    raise SystemExit(main())

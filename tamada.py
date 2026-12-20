"""Консольный запуск ИИ-тамады."""

import argparse
from pathlib import Path
import sys
from uuid import uuid4

import constants as const
import messages as msg
from event_analysis import analyze_event, load_config
from event_reporting import log_analysis
from knowledge import KnowledgeError
import presenter_run as presenter
from scenario_preview import build_scenario


def read_command(prompt):
    try:
        return input(prompt).strip().lower()
    except (EOFError, KeyboardInterrupt):
        return "выход"


def print_preview(session):
    rows = session["rows"]
    planned = session["result"].duration_min
    print(f"По плану: {planned} мин. В сценарии: {presenter.scenario_minutes(rows)} мин.")
    for row in rows:
        print(f"{row[const.ORDER]}. {row[const.TITLE]} · {row[const.DURATION_MIN]} мин. [{row[const.CARD_ID]}]")
    for tip in presenter.adjustment_messages(rows, session["extras"], planned):
        print(tip)
    if session["missing"]:
        print(msg.MISSING_BLOCKS.format(const.LIST_SEPARATOR.join(session["missing"])))


def show_host(session, report_dir=None):
    while True:
        planned, completed, remaining_minutes, balance = presenter.metrics(session)
        print(f"По плану: {planned} мин. Проведено по сценарию: {completed} мин.")
        if session.get("log_unavailable"):
            print(const.LOG_UNAVAILABLE, file=sys.stderr)
        if not session["remaining"]:
            print("Итоги сценария")
            print(f"Проведено блоков: {session['completed']} из {len(session['rows'])}. "
                  f"Пропущено: {session['skipped']}.")
            label = "Остаток до плана" if balance >= 0 else "Перебор относительно плана"
            print(f"{label}: {abs(balance)} мин.")
            print(presenter.analysis_totals(session))
            print(presenter.finish(session))
            if session["summary_save_error"]:
                print(msg.SUMMARY_SAVE_ERROR, file=sys.stderr)
            try:
                files = presenter.save_report(session, report_dir)
                print("Отчёты: " + ", ".join(str(path) for path in files.values()))
            except (OSError, ValueError, ImportError) as error:
                print(f"Не удалось сохранить отчёт ({type(error).__name__}).", file=sys.stderr)
            if read_command("Заново / выход: ") != "заново":
                return
            presenter.start(session)
            continue

        row, *following = session["remaining"]
        print(f"Блок {row[const.ORDER]} из {len(session['rows'])} · {row[const.TITLE]} "
              f"· {row[const.DURATION_MIN]} мин. [{row[const.CARD_ID]}]")
        print(row[const.SAY_TEXT])
        if following:
            print(f"Следующий блок: {following[0][const.TITLE]} · {following[0][const.DURATION_MIN]} мин.")
        print(f"Осталось по сценарию: {remaining_minutes} мин.")
        if session["paused"]:
            print("Сценарий на паузе.")
            choices = {"продолжить": presenter.repeat}
        else:
            choices = {"далее": presenter.advance, "стоп": presenter.pause,
                       "повтори": presenter.repeat, "не хотят": presenter.replace}
            if session["offer_skip"]:
                print("Подходящих запасных карточек нет. Можно пропустить этот блок.")
                choices["пропустить блок"] = lambda state: presenter.advance(state, skip=True)
        choices["заново"] = presenter.start
        command = read_command(" / ".join([*choices, "выход"]) + ": ")
        if command in {"выход", "exit", "q"}:
            return
        if command in choices:
            choices[command](session)
        else:
            print("Выберите одну из указанных команд.")


def main(argv=None):
    parser = argparse.ArgumentParser(description=msg.CLI_DESCRIPTION)
    parser.add_argument(const.EVENT_OPTION, required=True, type=Path, help=msg.EVENT_HELP_CLI)
    parser.add_argument("--host", action="store_true", help="Подтвердить сценарий и провести его в консоли.")
    parser.add_argument("--report-dir", type=Path, help="Сохранить CSV и три PNG после завершения режима ведущего.")
    args = parser.parse_args(argv)
    if args.report_dir is not None and not args.host:
        parser.error("--report-dir используется вместе с --host.")
    try:
        text = args.event.read_text(encoding=const.INPUT_ENCODING)
    except (OSError, UnicodeError):
        parser.error(msg.EVENT_READ_ERROR)
    try:
        settings = load_config()
        result = analyze_event(text, settings=settings)
    except OSError:
        parser.error(msg.CONFIG_READ_ERROR)
    except ValueError as error:
        parser.error(str(error))
    run_id = uuid4().hex
    try:
        log_analysis(text, result, run_id=run_id)
    except OSError:
        print(const.LOG_UNAVAILABLE, file=sys.stderr)
    print(result.message)
    if result.status != const.READY:
        print(presenter.analysis_totals({"analysis_records": [presenter.analysis_record(result)]}))
        return const.EXIT_SUCCESS
    if result.constraints:
        print(const.CONSTRAINTS_LABEL + const.CONSTRAINT_SEPARATOR.join(result.constraints))
    try:
        rows, missing, extras, reserves = build_scenario(
            text, result.event_type, result.duration_min, settings, constraints=result.constraints,
        )
    except (OSError, KnowledgeError):
        parser.error(msg.DATABASE_ERROR)
    if not rows:
        print(msg.NO_MATCH_HINT.format(const.NO_RESULTS))
        return const.EXIT_SUCCESS
    session = presenter.new_session(rows, missing, extras, reserves, result, run_id)
    print_preview(session)
    if args.host and read_command("Подтвердить сценарий? [да/нет]: ") in {"да", "д", "yes", "y"}:
        presenter.start(session)
        show_host(session, report_dir=args.report_dir)
    return const.EXIT_SUCCESS


if __name__ == const.MAIN_MODULE:
    raise SystemExit(main())

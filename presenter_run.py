"""Общие команды режима ведущего для Streamlit и консоли."""

import csv
from io import StringIO
import json
import os
from pathlib import Path

import constants as const
import host_analytics
import event_reporting


def scenario_minutes(rows):
    return sum(row[const.DURATION_MIN] for row in rows)


def new_session(rows, missing, extras, reserves, result, run_id):
    return dict(rows=rows, missing=missing, extras=extras, reserves=reserves,
                result=result, run_id=run_id)


def record_current(session):
    row = session["remaining"][0]
    try:
        event_reporting.log_block_shown(
            row[const.CARD_ID], row[const.ORDER], run_id=session["run_id"],
            title=row[const.TITLE], duration_min=row[const.DURATION_MIN], section=row.get(const.SECTION),
        )
    except OSError:
        session["log_unavailable"] = True


def log_host_action(session, action, row, *, request, response, source, replacement=None):
    try:
        event_reporting.log_host_action(
            action, request=request, response=response, source=source,
            run_id=session["run_id"], card_id=row[const.CARD_ID], order=row[const.ORDER],
            replacement_card_id=None if replacement is None else replacement[const.CARD_ID],
            path=event_reporting.LOG,
        )
    except OSError:
        session["log_unavailable"] = True


def start(session):
    if not session["rows"]:
        return False
    session.update(
        remaining=list(session["rows"]),
        alternatives={order: list(rows) for order, rows in session["reserves"].items()},
        completed_minutes=0,
        completed=0,
        outcomes=[],
        skipped=0,
        paused=False,
        offer_skip=False,
        summary=None,
        report_files={},
        summary_save_error=False,
    )
    record_current(session)
    return True


def advance(session, skip=False):
    if not session["remaining"] or session["paused"] or (skip and not session["offer_skip"]):
        return False
    row = session["remaining"].pop(0)
    session["outcomes"].append({
        "card_id": row[const.CARD_ID],
        "title": row[const.TITLE],
        "section": row.get(const.SECTION, session["result"].event_type),
        "planned_minutes": row[const.DURATION_MIN],
        "actual_minutes": 0 if skip else row[const.DURATION_MIN],
        "status": "skipped" if skip else "completed",
    })
    if skip:
        session["skipped"] += 1
        log_host_action(session, "skipped", row, request="Пропустить блок",
                        response="Блок пропущен.", source=const.REFUSED)
    else:
        session["completed"] += 1
        session["completed_minutes"] += row[const.DURATION_MIN]
    session["offer_skip"] = False
    if session["remaining"]:
        record_current(session)
    return True


def repeat(session):
    if not session["remaining"]:
        return False
    session["paused"] = False
    record_current(session)
    return True


def pause(session):
    if not session["remaining"]:
        return False
    session["paused"] = True
    return True


def replace(session):
    if not session["remaining"] or session["paused"]:
        return False
    remaining = session["remaining"]
    row = remaining[0]
    candidates = session["alternatives"].get(row[const.ORDER], [])
    log_host_action(session, "refused", row, request="Не хотят",
                    response="Ведущий отказался от текущей карточки.", source=const.REFUSED)
    if candidates:
        remaining[0] = candidates.pop(0)
        log_host_action(session, "replacement", row, request="Не хотят",
                        response="Найдена запасная карточка из того же раздела.",
                        source=const.BASE, replacement=remaining[0])
        session["offer_skip"] = False
        record_current(session)
    else:
        log_host_action(session, "replacement_unavailable", row, request="Не хотят",
                        response="Подходящих запасных карточек нет.", source=const.FALLBACK)
        session["offer_skip"] = True
    return True


def metrics(session):
    planned = session["result"].duration_min
    completed = session["completed_minutes"]
    remaining = scenario_minutes(session["remaining"])
    return planned, completed, remaining, planned - completed


def finish(session):
    if session["remaining"]:
        raise ValueError("Сценарий ещё не закончен.")
    if session["summary"] is None:
        planned, completed, _, _ = metrics(session)
        args = dict(planned_minutes=planned, actual_minutes=completed,
                    block_count=session["completed"], run_id=session["run_id"])
        try:
            session["summary"] = event_reporting.summarize(
                **args, journal_path=event_reporting.LOG
            )
        except OSError:
            session["summary"] = event_reporting.summarize(**args, token=const.EMPTY_TEXT)
            session["summary_save_error"] = True
    return session["summary"]



def build_report(session):
    if session["remaining"]:
        raise ValueError("Отчёт доступен после завершения сценария.")
    try:
        records = [json.loads(line) for line in
                   event_reporting.read_run_journal(session["run_id"], path=event_reporting.LOG).splitlines()]
    except OSError:
        records = []
    return host_analytics.build_analytics(
        planned_minutes=session["result"].duration_min,
        outcomes=session["outcomes"],
        analysis_records=records,
    )


def program_csv(rows):
    """Исходный план в формате FR-09; отличия сеанса — в report.csv."""
    fields = (const.ORDER, const.TYPE, const.TITLE, const.DURATION_MIN, const.CARD_ID, const.SAY_TEXT)
    stream = StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=fields, delimiter=";", extrasaction="ignore")
    writer.writeheader()
    for row in rows:
        writer.writerow({key: "'" + value if isinstance(value, str) and
                         (value.lstrip().startswith(("=", "+", "-", "@")) or value.startswith(("\r", "\t", "\n")))
                         else value for key, value in row.items()})
    return stream.getvalue().encode(const.TEXT_ENCODING)


def report_downloads(session):
    files = host_analytics.render_analytics(build_report(session))
    files["program.csv"] = program_csv(session["rows"])
    try:
        journal = event_reporting.read_run_journal(session["run_id"], path=event_reporting.LOG)
        if journal:
            files["journal.jsonl"] = journal.encode(const.TEXT_ENCODING)
    except OSError:
        pass
    return files


def save_report(session, output_dir):
    output_dir = Path(output_dir)
    files = report_downloads(session)
    output_dir.mkdir(parents=True, exist_ok=True)
    for name, data in files.items():
        path = output_dir / name
        if name == "journal.jsonl":
            fd = os.open(path, os.O_CREAT | os.O_WRONLY | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "wb") as stream:
                stream.write(data)
        else:
            path.write_bytes(data)
    return {name: output_dir / name for name in files}

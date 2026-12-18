"""Общие команды режима ведущего для Streamlit и консоли."""

import constants as const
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
            row[const.CARD_ID], row[const.ORDER], run_id=session["run_id"]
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
        skipped=0,
        paused=False,
        offer_skip=False,
        summary=None,
        summary_save_error=False,
    )
    record_current(session)
    return True


def advance(session, skip=False):
    if not session["remaining"] or session["paused"] or (skip and not session["offer_skip"]):
        return False
    row = session["remaining"].pop(0)
    if skip:
        session["skipped"] += 1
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
    candidates = session["alternatives"].get(remaining[0][const.ORDER], [])
    if candidates:
        remaining[0] = candidates.pop(0)
        session["offer_skip"] = False
        record_current(session)
    else:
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

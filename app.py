"""Форма и предварительный просмотр сценария в Streamlit."""

from uuid import uuid4

import pandas as pd
import streamlit as st

import constants as const
import messages as msg
from config import ConfigError
from event_analysis import analyze_event, load_config
from event_reporting import log_analysis
from knowledge import KnowledgeError
from scenario_preview import build_preview
from presenter_run import PresenterRun


def show_preview(event, result, settings):
    try:
        rows, missing, extras = build_preview(event, result.event_type, result.duration_min, settings)
    except (OSError, KnowledgeError):
        st.error(msg.DATABASE_ERROR)
        return

    if not rows:
        st.warning(msg.NO_MATCH_HINT.format(const.NO_RESULTS))
        return

    st.header(msg.PREVIEW_TITLE)
    table = pd.DataFrame.from_records(rows, columns=tuple(const.PREVIEW_COLUMNS))
    total = int(table[const.DURATION_MIN].sum())
    planned = result.duration_min
    st.write(msg.TIME_COMPARISON.format(planned, total))
    if total > planned:
        over = total - planned
        st.warning(msg.OVER_PLAN.format(over))
        longest = sorted(rows, key=lambda row: row[const.DURATION_MIN], reverse=True)
        for row in longest[:const.MAX_ADJUSTMENTS]:
            st.write(msg.SHORTEN_BLOCK.format(
                row[const.TITLE], row[const.CARD_ID], row[const.DURATION_MIN]
            ))
    elif total < planned:
        st.info(msg.UNDER_PLAN.format(planned - total))
        if not extras:
            st.write(msg.NO_EXTRA_BLOCKS)
        for card in extras:
            st.write(msg.ADD_BLOCK.format(
                card[const.TITLE], card[const.ID], card[const.DURATION_MIN]
            ))
    if missing:
        st.warning(msg.MISSING_BLOCKS.format(const.LIST_SEPARATOR.join(missing)))

    st.dataframe(
        table,
        column_order=tuple(const.PREVIEW_COLUMNS),
        column_config=const.PREVIEW_COLUMNS,
        hide_index=True,
    )
    with st.expander(msg.HOST_HINTS):
        for row in rows:
            st.write(msg.CARD_HEADING.format(row[const.ORDER], row[const.TITLE], row[const.CARD_ID]))
            st.write(row[const.SAY_TEXT])
    st.caption(msg.PREVIEW_NOTE)

    return rows


def show_presenter(run):
    st.header(msg.PRESENTER_TITLE)
    card = run.current
    if card is not None:
        st.subheader(card[const.TITLE])
        st.write(card[const.SAY_TEXT])
        number = run.index + const.FIRST_BLOCK_NUMBER
        st.caption(msg.BLOCK_PROGRESS.format(number, len(run.cards), card[const.DURATION_MIN]))
        try:
            run.record_visible()
        except OSError:
            st.caption(const.LOG_UNAVAILABLE)
        st.button(msg.NEXT_BUTTON, key=const.NEXT_KEY, on_click=run.advance)
    elif run.finished:
        try:
            st.text(run.summary())
        except OSError:
            st.text(run.summary(save=False))
            st.caption(msg.SUMMARY_SAVE_ERROR)
    else:
        st.button(msg.START_BUTTON, key=const.START_KEY, on_click=run.advance)


def main():
    st.set_page_config(page_title=const.APP_TITLE)
    st.title(const.APP_TITLE)
    st.write(msg.INTRO)
    with st.form(const.EVENT_FORM):
        event = st.text_area(
            msg.EVENT_LABEL,
            placeholder=msg.EVENT_EXAMPLE,
            help=msg.EVENT_HELP,
        )
        submitted = st.form_submit_button(msg.SUBMIT_BUTTON, type=const.PRIMARY_BUTTON)

    if not submitted:
        run = st.session_state.get(const.RUN_STATE)
        if run is not None:
            show_presenter(run)
        return
    st.session_state.pop(const.RUN_STATE, None)
    if not event.strip():
        st.warning(msg.EMPTY_DESCRIPTION)
        return

    try:
        with st.spinner(msg.BUILDING):
            settings = load_config()
            result = analyze_event(event, settings=settings)
    except ConfigError as error:
        st.error(str(error))
        return
    except (OSError, ValueError, KeyError, TypeError):
        st.error(msg.CONFIG_LOAD_ERROR)
        return

    run_id = uuid4().hex
    try:
        log_analysis(event, result, run_id=run_id)
    except OSError:
        st.caption(const.LOG_UNAVAILABLE)

    if result.status != const.READY:
        st.warning(result.message)
        return
    st.write(msg.EVENT_HEADING.format(result.event_type))
    if result.constraints:
        st.text(const.CONSTRAINTS_LABEL + const.CONSTRAINT_SEPARATOR.join(result.constraints))
    rows = show_preview(event, result, settings)
    if rows:
        run = PresenterRun(run_id, result.duration_min, tuple(rows))
        st.session_state[const.RUN_STATE] = run
        show_presenter(run)


if __name__ == const.MAIN_MODULE:
    main()

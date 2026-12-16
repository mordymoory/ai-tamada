"""Форма и предварительный просмотр сценария в Streamlit."""

from html import escape
from pathlib import Path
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


STYLESHEET = Path(__file__).with_name("streamlit_ui.css")
HERO = """
<section class="cue-hero">
  <h1>ИИ-тамада</h1>
  <p>Соберите сценарий праздника и проверьте, на сколько минут он рассчитан.</p>
  <svg class="cue-hero-art" viewBox="0 0 400 246" fill="none" aria-hidden="true">
    <g transform="translate(78 30) rotate(-12 152 96)">
      <rect x="4" y="7" width="237" height="155" rx="14" fill="#bb98ee"/>
      <path d="M22 37h201M22 130h201" stroke="#38204a" stroke-dasharray="3 7"/>
      <path d="M24 99h25l12-30 14 53 12-29h118" stroke="#38204a" stroke-width="3"/>
    </g>
    <g transform="translate(174 113) rotate(12 100 48)">
      <path d="M16 0h175a14 14 0 0 1 14 14v16a16 16 0 0 0 0 32v16a14 14 0 0 1-14 14H16A14 14 0 0 1 2 78V62a16 16 0 0 0 0-32V14A14 14 0 0 1 16 0Z" fill="#f3bf98"/>
      <path d="M153 9v74" stroke="#573550" stroke-dasharray="3 5"/>
      <path d="M38 31h74M38 48h51M38 65h64" stroke="#573550" stroke-width="3"/>
    </g>
  </svg>
</section>
"""


def show_timeline(rows):
    """Показать карточки ведущего списком, который помещается и на телефоне."""
    items = []
    for row in rows:
        number = row["order"]
        kind = escape(row["type"].capitalize())
        title = escape(row["title"])
        minutes = row["duration_min"]
        script = escape(row["say_text"]).replace("\n", "<br>")
        card_id = escape(row["card_id"])
        items.append(f"""
<li>
  <details>
    <summary>
      <span class="cue-n">{number:02d}</span>
      <span class="cue-name"><span class="cue-kind">{kind}</span><strong>{title}</strong></span>
      <span class="cue-duration">{minutes} мин.
        <svg class="cue-chevron" viewBox="0 0 16 16" aria-hidden="true">
          <path d="m3 6 5 5 5-5" fill="none" stroke="currentColor" stroke-width="1.5"/>
        </svg>
      </span>
    </summary>
    <p class="cue-script">{script}<small>Карточка {card_id}</small></p>
  </details>
</li>""")
    st.markdown('<ol class="cue-list" role="list">' + "".join(items) + "</ol>",
                unsafe_allow_html=True)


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
    st.markdown(
        f'<dl class="cue-time-panel">'
        f'<div><dt>По плану</dt><dd>{planned} <small>мин.</small></dd></div>'
        f'<div><dt>В сценарии</dt><dd>{total} <small>мин.</small></dd></div></dl>',
        unsafe_allow_html=True,
    )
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
    st.subheader("Порядок блоков")
    st.caption("Раскройте блок, чтобы увидеть подсказку ведущему.")
    show_timeline(rows)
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
    st.markdown(f"<style>{STYLESHEET.read_text(encoding=const.TEXT_ENCODING)}</style>", unsafe_allow_html=True)
    st.markdown(HERO, unsafe_allow_html=True)
    st.header("Опишите праздник")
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

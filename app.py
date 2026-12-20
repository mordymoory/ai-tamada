"""Форма и предварительный просмотр сценария в Streamlit."""

from html import escape
from inspect import signature
from pathlib import Path
from uuid import uuid4

import pandas as pd
import streamlit as st

import constants as const
import messages as msg
from config import ConfigError
from event_analysis import analyze_event, load_config
from event_reporting import log_analysis
import presenter_run as presenter
from knowledge import KnowledgeError
from scenario_preview import build_scenario


ROOT = Path(__file__).parent


def show_opening():
    css = (ROOT / "streamlit_ui.css").read_text(encoding="utf-8")
    landing = (ROOT / "landing.html").read_text(encoding="utf-8")
    st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)
    if "unsafe_allow_javascript" in signature(st.html).parameters:
        scripts = "\n".join((ROOT / name).read_text(encoding="utf-8")
                            for name in ("interface.js", "scene.js"))
        st.html(f"{landing}<script>{scripts}</script>", unsafe_allow_javascript=True)
    else:
        st.markdown(landing, unsafe_allow_html=True)


def show_timeline(rows):
    """Показать карточки ведущего списком, который помещается и на телефоне."""
    items = []
    elapsed = 0
    for row in rows:
        start = f"{elapsed // 60:02d}:{elapsed % 60:02d}"
        elapsed += row["duration_min"]
        kind = escape(row["type"].capitalize())
        title = escape(row["title"])
        minutes = row["duration_min"]
        script = escape(row["say_text"]).replace("\n", "<br>")
        card_id = escape(row["card_id"])
        items.append(f"""
<li>
  <details>
    <summary>
      <span class="cue-n">{start}</span>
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


def show_preview(rows, missing, extras, planned):
    table = pd.DataFrame.from_records(rows, columns=tuple(const.PREVIEW_COLUMNS))
    total = presenter.scenario_minutes(rows)
    st.markdown(
        f'<dl class="cue-time-panel">'
        f'<div><dt>По плану</dt><dd>{planned} <small>мин.</small></dd></div>'
        f'<div><dt>В сценарии</dt><dd>{total} <small>мин.</small></dd></div></dl>',
        unsafe_allow_html=True,
    )
    tips = iter(presenter.adjustment_messages(rows, extras, planned))
    heading = next(tips, None)
    if heading:
        (st.warning if total > planned else st.info)(heading)
        for tip in tips:
            st.write(tip)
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


def start_scenario():
    presenter.start(st.session_state[const.RUN_STATE])


def advance_scenario(skip=False):
    presenter.advance(st.session_state[const.RUN_STATE], skip)


def repeat_block():
    presenter.repeat(st.session_state[const.RUN_STATE])


def pause_scenario():
    presenter.pause(st.session_state[const.RUN_STATE])


def replace_block():
    presenter.replace(st.session_state[const.RUN_STATE])


def show_host(session):
    remaining = session["remaining"]
    planned, completed_minutes, remaining_minutes, balance = presenter.metrics(session)
    st.header("Режим ведущего" if remaining else "Итоги сценария")
    if session.get("log_unavailable"):
        st.caption("Локальный журнал недоступен.")
    if remaining:
        row = remaining[0]
        st.subheader(f"Блок {row['order']} из {len(session['rows'])} · {row['title']}")
        st.caption(f"Плановое время блока — {row['duration_min']} мин.")
        st.text(row["say_text"])
        if len(remaining) > 1:
            st.caption(f"Следующий блок — {remaining[1]['title']} · {remaining[1]['duration_min']} мин.")
        else:
            st.caption("Это последний блок сценария.")

        paused = session["paused"]
        if paused:
            st.info("Сценарий на паузе.")
        controls = st.columns(5)
        controls[0].button("Далее", key=const.NEXT_KEY, on_click=advance_scenario, disabled=paused, type="primary")
        controls[1].button("Стоп", on_click=pause_scenario, disabled=paused)
        controls[2].button("Продолжить" if paused else "Повтори", on_click=repeat_block)
        controls[3].button("Заново", on_click=start_scenario)
        controls[4].button("Не хотят", on_click=replace_block, disabled=paused)
        if session["offer_skip"]:
            st.info("Подходящих запасных карточек нет. Можно пропустить этот блок.")
            st.button("Пропустить блок", on_click=advance_scenario, args=(True,), disabled=paused)
    else:
        st.success(f"Проведено блоков: {session['completed']} из {len(session['rows'])}. "
                   f"Пропущено: {session['skipped']}.")
        summary = presenter.finish(session)
        if session["summary_save_error"]:
            st.caption(msg.SUMMARY_SAVE_ERROR)
        st.caption(presenter.analysis_totals(session))
        st.text(summary)
        if st.button("Подготовить отчёт", key="prepare_host_report"):
            try:
                session["report_files"] = presenter.report_downloads(session)
            except (OSError, ValueError, ImportError) as error:
                st.warning(f"Не удалось подготовить отчёт ({type(error).__name__}).")
        for filename, data in session.get("report_files", {}).items():
            mime = ("image/png" if filename.endswith(".png") else
                    "application/x-ndjson" if filename.endswith(".jsonl") else "text/csv")
            st.download_button(f"Скачать {filename}", data, file_name=filename, mime=mime,
                               key=f"host_download_{filename}")
        st.button("Заново", on_click=start_scenario)

    totals = st.columns(3)
    totals[0].metric("По плану", f"{planned} мин.")
    totals[1].metric("Проведено по сценарию", f"{completed_minutes} мин.")
    if remaining:
        totals[2].metric("Осталось по сценарию", f"{remaining_minutes} мин.")
        st.caption(f"Расчётная длительность сценария — {completed_minutes + remaining_minutes} мин.")
    else:
        label = "Остаток до плана" if balance >= 0 else "Перебор относительно плана"
        totals[2].metric(label, f"{abs(balance)} мин.")


def prepare_scenario(event):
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

    records = st.session_state.setdefault("analysis_records", [])
    records.append(presenter.analysis_record(result))
    run_id = uuid4().hex
    try:
        log_analysis(event, result, run_id=run_id)
    except OSError:
        st.caption("Локальный журнал недоступен.")

    if result.status != const.READY:
        st.warning(result.message)
        return
    try:
        with st.spinner("Подбираем карточки и считаем минуты…"):
            rows, missing, extras, reserves = build_scenario(
                event, result.event_type, result.duration_min, settings, constraints=result.constraints,
            )
    except (OSError, KnowledgeError):
        st.error(msg.DATABASE_ERROR)
        return
    if not rows:
        st.warning(msg.NO_MATCH_HINT.format(const.NO_RESULTS))
        return
    st.session_state[const.RUN_STATE] = presenter.new_session(
        rows, missing, extras, reserves, result, run_id, analysis_records=records
    )


def main():
    st.set_page_config(page_title=const.APP_TITLE, layout="wide")
    show_opening()
    st.markdown('<div id="create"></div>', unsafe_allow_html=True)
    with st.container(key="event_workbench"):
        st.markdown('<p class="workbench-index">01 / ОПИСАНИЕ</p>', unsafe_allow_html=True)
        st.header("Опишите праздник")
        with st.form(const.EVENT_FORM):
            event = st.text_area(
                msg.EVENT_LABEL,
                placeholder=msg.EVENT_EXAMPLE,
                help=msg.EVENT_HELP,
            )
            submitted = st.form_submit_button(msg.SUBMIT_BUTTON, type=const.PRIMARY_BUTTON)
        if submitted:
            st.session_state.pop(const.RUN_STATE, None)
            prepare_scenario(event)

    session = st.session_state.get(const.RUN_STATE)
    if session is None:
        return
    if "remaining" in session:
        show_host(session)
        return

    with st.container(key="scenario_workbench"):
        st.markdown('<p class="workbench-index">02 / СЦЕНАРИЙ</p>', unsafe_allow_html=True)
        st.header(msg.PREVIEW_TITLE)
        result = session["result"]
        st.caption("Разбор через GigaChat" if result.source == "base" else "Локальный разбор по ключевым словам")
        st.write(msg.EVENT_HEADING.format(result.event_type))
        if result.constraints:
            st.text(const.CONSTRAINTS_LABEL + const.CONSTRAINT_SEPARATOR.join(result.constraints))
        show_preview(session["rows"], session["missing"], session["extras"], result.duration_min)
        st.button("Подтвердить сценарий", key=const.START_KEY, on_click=start_scenario, type="primary")


if __name__ == const.MAIN_MODULE:
    main()

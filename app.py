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
import event_reporting
from event_reporting import log_analysis, log_block_shown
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
    st.header(msg.PREVIEW_TITLE)
    table = pd.DataFrame.from_records(rows, columns=tuple(const.PREVIEW_COLUMNS))
    total = int(table[const.DURATION_MIN].sum())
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


def show_current_in_log(session):
    row = session["remaining"][0]
    try:
        log_block_shown(row["card_id"], row["order"], run_id=session["run_id"])
    except OSError:
        session["log_unavailable"] = True


def start_scenario():
    session = st.session_state[const.RUN_STATE]
    session.update(
        remaining=list(session["rows"]),
        alternatives={order: list(rows) for order, rows in session["reserves"].items()},
        completed_minutes=0,
        completed=0,
        skipped=0,
        paused=False,
        offer_skip=False,
        summary=None,
    )
    show_current_in_log(session)


def advance_scenario(skip=False):
    session = st.session_state[const.RUN_STATE]
    row = session["remaining"].pop(0)
    if skip:
        session["skipped"] += 1
    else:
        session["completed"] += 1
        session["completed_minutes"] += row["duration_min"]
    session["offer_skip"] = False
    if session["remaining"]:
        show_current_in_log(session)


def repeat_block():
    session = st.session_state[const.RUN_STATE]
    session["paused"] = False
    show_current_in_log(session)


def pause_scenario():
    st.session_state[const.RUN_STATE]["paused"] = True


def replace_block():
    session = st.session_state[const.RUN_STATE]
    remaining = session["remaining"]
    candidates = session["alternatives"][remaining[0]["order"]]
    if candidates:
        remaining[0] = candidates.pop(0)
        show_current_in_log(session)
    else:
        session["offer_skip"] = True


def show_host(session):
    remaining = session["remaining"]
    planned = session["result"].duration_min
    completed_minutes = session["completed_minutes"]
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
        if session["summary"] is None:
            summary_args = dict(
                planned_minutes=planned, actual_minutes=completed_minutes,
                block_count=session["completed"], run_id=session["run_id"],
            )
            try:
                # После окончания сохраняем сводку из фактических итогов показа.
                session["summary"] = event_reporting.summarize(
                    **summary_args, journal_path=event_reporting.LOG,
                )
            except OSError:
                session["summary"] = event_reporting.summarize(**summary_args, token=const.EMPTY_TEXT)
                st.caption(msg.SUMMARY_SAVE_ERROR)
        st.text(session["summary"])
        st.button("Заново", on_click=start_scenario)

    totals = st.columns(3)
    totals[0].metric("По плану", f"{planned} мин.")
    totals[1].metric("Проведено по сценарию", f"{completed_minutes} мин.")
    if remaining:
        remaining_minutes = sum(row["duration_min"] for row in remaining)
        totals[2].metric("Осталось по сценарию", f"{remaining_minutes} мин.")
        st.caption(f"Расчётная длительность сценария — {completed_minutes + remaining_minutes} мин.")
    else:
        balance = planned - completed_minutes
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
                event, result.event_type, result.duration_min, settings,
            )
    except (OSError, KnowledgeError):
        st.error(msg.DATABASE_ERROR)
        return
    if not rows:
        st.warning(msg.NO_MATCH_HINT.format(const.NO_RESULTS))
        return
    st.session_state[const.RUN_STATE] = dict(
        rows=rows, missing=missing, extras=extras, reserves=reserves, result=result, run_id=run_id,
    )


def main():
    st.set_page_config(page_title=const.APP_TITLE, layout="wide")
    show_opening()
    st.markdown('<div id="create"></div>', unsafe_allow_html=True)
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

    result = session["result"]
    st.caption("Разбор через GigaChat" if result.source == "base" else "Локальный разбор по ключевым словам")
    st.write(msg.EVENT_HEADING.format(result.event_type))
    if result.constraints:
        st.text(const.CONSTRAINTS_LABEL + const.CONSTRAINT_SEPARATOR.join(result.constraints))
    show_preview(session["rows"], session["missing"], session["extras"], result.duration_min)
    st.button("Подтвердить сценарий", key=const.START_KEY, on_click=start_scenario, type="primary")


if __name__ == const.MAIN_MODULE:
    main()

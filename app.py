"""Форма и предварительный просмотр сценария в Streamlit."""

from html import escape
from inspect import signature
from pathlib import Path
from uuid import uuid4

import streamlit as st

from event_analysis import analyze_event, load_config
from event_reporting import log_analysis, log_block_shown
from knowledge import KnowledgeError, NO_RESULTS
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


def show_preview(rows, missing, planned):
    st.header("Предварительный сценарий")
    total = sum(row["duration_min"] for row in rows)
    st.markdown(
        f'<dl class="cue-time-panel">'
        f'<div><dt>По плану</dt><dd>{planned} <small>мин.</small></dd></div>'
        f'<div><dt>В сценарии</dt><dd>{total} <small>мин.</small></dd></div></dl>',
        unsafe_allow_html=True,
    )
    if total > planned:
        st.warning(f"Сценарий длиннее плана на {total - planned} мин.")
    elif total < planned:
        st.info(f"До запланированного времени осталось {planned - total} мин.")
    if missing:
        st.warning("Нет карточек с указанным временем для блоков: " + ", ".join(missing) + ".")

    st.subheader("Порядок блоков")
    st.caption("Раскройте блок, чтобы увидеть подсказку ведущему.")
    show_timeline(rows)
    with st.expander("Сценарий в таблице"):
        st.dataframe(
            rows,
            column_order=("order", "type", "title", "duration_min"),
            column_config={
                "order": "№",
                "type": "Блок",
                "title": "Карточка",
                "duration_min": "Минуты",
            },
            hide_index=True,
        )
    st.caption("Подборка подходит для детей и не требует алкоголя, музыки или микрофона. "
               "Сверьте карточки с остальными пожеланиями перед праздником.")


def show_current_in_log(session):
    row = session["remaining"][0]
    try:
        log_block_shown(row["card_id"], row["order"], run_id=session["run_id"])
    except OSError:
        session["log_unavailable"] = True


def start_scenario():
    session = st.session_state["scenario"]
    session.update(
        remaining=list(session["rows"]),
        alternatives={order: list(rows) for order, rows in session["reserves"].items()},
        completed_minutes=0,
        completed=0,
        skipped=0,
        paused=False,
        offer_skip=False,
    )
    show_current_in_log(session)


def advance_scenario(skip=False):
    session = st.session_state["scenario"]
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
    session = st.session_state["scenario"]
    session["paused"] = False
    show_current_in_log(session)


def pause_scenario():
    st.session_state["scenario"]["paused"] = True


def replace_block():
    session = st.session_state["scenario"]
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
        controls[0].button("Далее", on_click=advance_scenario, disabled=paused, type="primary")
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
        st.warning("Добавьте описание праздника: например, «День рождения на 20 минут».")
        return

    try:
        with st.spinner("Разбираем описание праздника…"):
            settings = load_config()
            result = analyze_event(event, settings=settings)
    except (OSError, ValueError, KeyError, TypeError):
        st.error("Не удалось прочитать настройки проекта. Проверьте config.json.")
        return

    run_id = uuid4().hex
    try:
        log_analysis(event, result, run_id=run_id)
    except OSError:
        st.caption("Локальный журнал недоступен.")

    if result.status != "ready":
        st.warning(result.message)
        return
    try:
        with st.spinner("Подбираем карточки и считаем минуты…"):
            rows, missing, reserves = build_scenario(event, result.event_type, result.duration_min, settings)
    except (OSError, KnowledgeError):
        st.error("Не удалось загрузить базу карточек. Проверьте data/knowledge.json и knowledge.sha256.")
        return
    if not rows:
        st.warning(f"{NO_RESULTS}. Попробуйте уточнить описание праздника.")
        return
    st.session_state["scenario"] = dict(
        rows=rows, missing=missing, reserves=reserves, result=result, run_id=run_id,
    )


def main():
    st.set_page_config(page_title="ИИ-тамада", layout="wide")
    show_opening()
    st.markdown('<div id="create"></div>', unsafe_allow_html=True)
    st.header("Опишите праздник")
    st.caption("Укажите тип события, длительность и ограничения.")
    with st.form("event_form"):
        event = st.text_area(
            "Описание праздника",
            placeholder="Семейный день рождения на 20 минут. Будут дети. Без музыки.",
        )
        submitted = st.form_submit_button("Собрать сценарий", type="primary")
    if submitted:
        st.session_state.pop("scenario", None)
        prepare_scenario(event)

    session = st.session_state.get("scenario")
    if session is None:
        return
    if "remaining" in session:
        show_host(session)
        return

    result = session["result"]
    st.caption("Разбор через GigaChat" if result.source == "base" else "Локальный разбор по ключевым словам")
    st.write(f"Тип праздника: **{result.event_type}**.")
    if result.constraints:
        st.text("Ограничения: " + "; ".join(result.constraints))
    show_preview(session["rows"], session["missing"], result.duration_min)
    st.button("Подтвердить сценарий", on_click=start_scenario, type="primary")


if __name__ == "__main__":
    main()

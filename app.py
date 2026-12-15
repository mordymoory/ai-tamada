"""Форма и предварительный просмотр сценария в Streamlit."""

from uuid import uuid4

import streamlit as st

from event_analysis import analyze_event, load_config
from event_reporting import log_analysis
from knowledge import KnowledgeError, NO_RESULTS
from scenario_preview import build_preview


def show_preview(event, result, settings):
    try:
        rows, missing = build_preview(event, result.event_type, result.duration_min, settings)
    except (OSError, KnowledgeError):
        st.error("Не удалось загрузить базу карточек. Проверьте data/knowledge.json и knowledge.sha256.")
        return

    if not rows:
        st.warning(f"{NO_RESULTS}. Попробуйте уточнить описание праздника.")
        return

    st.header("Предварительный сценарий")
    total = sum(row["duration_min"] for row in rows)
    planned = result.duration_min
    st.write(f"По плану: **{planned} мин.** · В сценарии: **{total} мин.**")
    if total > planned:
        st.warning(f"Сценарий длиннее плана на {total - planned} мин.")
    elif total < planned:
        st.info(f"До запланированного времени осталось {planned - total} мин.")
    if missing:
        st.warning("Нет карточек с указанным временем для блоков: " + ", ".join(missing) + ".")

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
    with st.expander("Подсказки ведущему"):
        for row in rows:
            st.write(f"{row['order']}. {row['title']} ({row['card_id']})")
            st.write(row["say_text"])
    st.caption("Подборка подходит для детей и не требует алкоголя, музыки или микрофона. "
               "Сверьте карточки с остальными пожеланиями перед праздником.")


def main():
    st.set_page_config(page_title="ИИ-тамада")
    st.title("ИИ-тамада")
    st.write("Соберите сценарий праздника из готовых карточек.")
    with st.form("event_form"):
        event = st.text_area(
            "Описание праздника",
            placeholder="Семейный день рождения на 20 минут. Будут дети. Без музыки.",
            help="Укажите, что за праздник, сколько есть времени и какие есть ограничения.",
        )
        submitted = st.form_submit_button("Собрать сценарий", type="primary")

    if not submitted:
        return
    if not event.strip():
        st.warning("Добавьте описание праздника: например, «День рождения на 20 минут».")
        return

    try:
        with st.spinner("Подбираем сценарий…"):
            settings = load_config()
            result = analyze_event(event, settings=settings)
    except (OSError, ValueError, KeyError, TypeError):
        st.error("Не удалось прочитать настройки проекта. Проверьте config.json.")
        return

    try:
        log_analysis(event, result, run_id=uuid4().hex)
    except OSError:
        st.caption("Локальный журнал недоступен.")

    if result.status != "ready":
        st.warning(result.message)
        return
    st.write(f"Тип праздника: **{result.event_type}**.")
    if result.constraints:
        st.text("Ограничения: " + "; ".join(result.constraints))
    show_preview(event, result, settings)


if __name__ == "__main__":
    main()

"""Форма и предварительный просмотр сценария в Streamlit."""

from html import escape
from inspect import signature
from pathlib import Path
from uuid import uuid4

import streamlit as st

from event_analysis import analyze_event, load_config
from event_reporting import log_analysis
from knowledge import KnowledgeError, NO_RESULTS
from scenario_preview import build_preview


STYLESHEET = Path(__file__).with_name("streamlit_ui.css")
HERO = """
<section class="cue-hero">
  <h1>ИИ-тамада</h1>
  <p>Соберите сценарий праздника и проверьте, на сколько минут он рассчитан.</p>
  <div class="cue-hero-art" aria-hidden="true">
    <svg class="cue-ticket cue-ticket-back" viewBox="0 0 400 246" fill="none">
      <g transform="translate(78 30) rotate(-12 152 96)">
        <rect x="4" y="7" width="237" height="155" rx="14" fill="#c5dcff"/>
        <path d="M22 37h201M22 130h201" stroke="#174478" stroke-dasharray="3 7"/>
        <path d="M24 99h25l12-30 14 53 12-29h118" stroke="#174478" stroke-width="3"/>
      </g>
    </svg>
    <svg class="cue-ticket cue-ticket-front" viewBox="0 0 400 246" fill="none">
      <g transform="translate(174 113) rotate(12 100 48)">
        <path d="M16 0h175a14 14 0 0 1 14 14v16a16 16 0 0 0 0 32v16a14 14 0 0 1-14 14H16A14 14 0 0 1 2 78V62a16 16 0 0 0 0-32V14A14 14 0 0 1 16 0Z" fill="#ffc0c4"/>
        <path d="M153 9v74" stroke="#8c2535" stroke-dasharray="3 5"/>
        <path d="M38 31h74M38 48h51M38 65h64" stroke="#8c2535" stroke-width="3"/>
      </g>
    </svg>
  </div>
</section>
"""
HERO_TILT = """
<script>
(() => {
  const hero = document.querySelector(".cue-hero");
  if (!hero || hero.dataset.tiltReady) return;
  hero.dataset.tiltReady = "true";

  const motion = matchMedia("(hover: hover) and (pointer: fine) and (prefers-reduced-motion: no-preference)");
  hero.addEventListener("pointermove", (event) => {
    if (!motion.matches || event.pointerType === "touch") return;
    const bounds = hero.getBoundingClientRect();
    const x = (event.clientX - bounds.left) / bounds.width - 0.5;
    const y = (event.clientY - bounds.top) / bounds.height - 0.5;
    hero.style.setProperty("--cue-tilt-x", `${-y * 22}deg`);
    hero.style.setProperty("--cue-tilt-y", `${x * 28}deg`);
  });
  hero.addEventListener("pointerleave", () => {
    hero.style.removeProperty("--cue-tilt-x");
    hero.style.removeProperty("--cue-tilt-y");
  });
})();
</script>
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


def main():
    st.set_page_config(page_title="ИИ-тамада")
    st.markdown(f"<style>{STYLESHEET.read_text(encoding='utf-8')}</style>", unsafe_allow_html=True)
    st.markdown(HERO, unsafe_allow_html=True)
    if "unsafe_allow_javascript" in signature(st.html).parameters:
        st.html(HERO_TILT, unsafe_allow_javascript=True, width="content")
    st.header("Опишите праздник")
    st.caption("Укажите тип события, длительность и ограничения.")
    with st.form("event_form"):
        event = st.text_area(
            "Описание праздника",
            placeholder="Семейный день рождения на 20 минут. Будут дети. Без музыки.",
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

"""Главный экран ИИ-тамады."""

from uuid import uuid4

import streamlit as st

from event_analysis import analyze_event
from event_reporting import log_analysis

st.title("ИИ-тамада")
st.write("Опишите праздник, укажите длительность и ограничения.")
event = st.text_area("Описание праздника", placeholder="День рождения на 90 минут. Без активных игр.")

if st.button("Проверить описание"):
    try:
        result = analyze_event(event)
    except ValueError as error:
        st.warning(str(error))
    else:
        try:
            log_analysis(event, result, run_id=uuid4().hex)
        except OSError:
            st.caption("Локальный журнал недоступен.")
        if result.status == "ready":
            st.success(result.message)
            if result.constraints:
                st.write("Ограничения: " + "; ".join(result.constraints))
        else:
            st.warning(result.message)

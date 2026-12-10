"""Основной экран ИИ-тамады."""

import streamlit as st

from tamada import check_event

st.title("ИИ-тамада")
st.write("Опишите праздник, сколько времени есть и что важно учесть.")
event = st.text_area(
    "Описание праздника",
    placeholder="День рождения на 90 минут. Будут дети. Без алкоголя.",
)

if st.button("Проверить описание"):
    try:
        message = check_event(event)
    except ValueError as error:
        st.warning(str(error))
    else:
        st.info(message)

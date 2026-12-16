"""Нормализация русского текста для поиска и разбора события."""

import constants as const


def normalize(text):
    return const.SPACE.join(text.casefold().replace(const.LETTER_YO, const.LETTER_E).split())

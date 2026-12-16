"""Сборка таблицы из выбранных карточек и расчёт времени."""

from pathlib import Path

import pandas as pd

from knowledge import KnowledgeError, load_knowledge


ROOT = Path(__file__).resolve().parent
DATABASE = ROOT / "data" / "knowledge.json"
HASH_FILE = ROOT / "knowledge.sha256"
COLUMNS = ("тип", "название", "минуты", "реплика", "card_id")
SAFE_TAGS = {"дети", "без алкоголя", "без пошлости", "без микрофона", "без музыки"}
BLOCK_TAGS = {"встреча", "тост", "конкурс", "перерыв", "танец", "финал"}
FORBIDDEN_TAGS = {"политика", "здоровье", "религия", "национальность"}
MAX_SUGGESTIONS = 2


def load_cards():
    parts = HASH_FILE.read_text(encoding="utf-8").split(maxsplit=1)
    if not parts:
        raise KnowledgeError("Файл контрольной суммы пуст.")
    return load_knowledge(DATABASE, expected_sha256=parts[0]).cards


def is_bad_card(card):
    # пустая реплика
    if str(card.get("body", "")).strip() == "":
        return True

    # Для расчёта нужна реальная положительная длительность.
    minutes = card.get("duration_min")
    if type(minutes) is not int or minutes < 1:
        return True

    # предупреждение
    if card.get("warning"):
        return True

    # запрещённые теги
    tags = card.get("tags", [])
    if FORBIDDEN_TAGS.intersection(tags):
        return True

    return False


def make_table(selected_ids, cards):
    rows = []
    errors = []

    by_id = {}
    for card in cards:
        by_id[card["id"]] = card

    for cid in selected_ids:
        if cid not in by_id:
            errors.append("Нет в базе: " + cid)
            continue

        card = by_id[cid]

        if is_bad_card(card):
            errors.append("Отклонена карточка: " + cid)
            continue

        rows.append({
            "тип": card["type"],
            "название": card["title"],
            "минуты": card["duration_min"],
            "реплика": str(card["body"]).strip(),
            "card_id": cid
        })

    df = pd.DataFrame(rows, columns=COLUMNS)
    return df, errors


def count_time(df, target):
    total = 0
    for m in df["минуты"]:
        total = total + m

    diff = target - total

    if diff > 0:
        status = "остаток " + str(diff) + " мин"
    elif diff < 0:
        status = "перебор " + str(-diff) + " мин"
    else:
        status = "ровно в цель"

    return total, diff, status


def suggest_fix(df, cards, target):
    _, diff, _ = count_time(df, target)
    used = set(df["card_id"])
    by_id = {card["id"]: card for card in cards}
    sections = {by_id[cid]["section"] for cid in used if cid in by_id}
    sections.add("универсальное")
    candidates = [
        card for card in cards
        if card["id"] not in used
        and card["section"] in sections
        and not is_bad_card(card)
        and card["type"] != "запасной"
        and SAFE_TAGS.issubset(card["tags"])
        and "нужна музыка" not in card["tags"]
    ]
    answers = []

    if diff == 0:
        return ["Всё ок, правки не нужны"]

    if diff > 0:
        # не хватает минут — ищем карточку из базы
        found_exact = False

        for card in candidates:
            if card["duration_min"] == diff:
                answers.append(
                    "Добавить " + card["id"] + " («" + card["title"] + "», " +
                    str(card["duration_min"]) + " мин) — закроет остаток"
                )
                found_exact = True

        # если ровной нет — берём максимальную, что влезает в остаток
        if not found_exact:
            best = None
            for card in candidates:
                if card["duration_min"] <= diff:
                    if best is None or card["duration_min"] > best["duration_min"]:
                        best = card

            if best is not None:
                left = diff - best["duration_min"]
                answers.append(
                    "Добавить " + best["id"] + " («" + best["title"] + "», " +
                    str(best["duration_min"]) + " мин), останется ещё " + str(left) + " мин"
                )
            else:
                answers.append("Подходящей карточки на остаток нет")

    else:
        # перебор — можно убрать карточку или заменить на более короткую
        over = -diff

        for _, row in df.iterrows():
            if row["минуты"] == over:
                answers.append(
                    "Убрать " + row["card_id"] + " («" + row["название"] + "»)"
                )

        if len(answers) == 0:
            # ищем замену: карточку из сценария меняем на более короткую из базы
            for _, row in df.iterrows():
                need = row["минуты"] - over
                if need <= 0:
                    continue
                original = by_id.get(row["card_id"])
                if original is None:
                    continue
                original_blocks = set(original["tags"]).intersection(BLOCK_TAGS)
                for card in candidates:
                    if (
                        card["duration_min"] == need
                        and card["type"] == original["type"]
                        and original_blocks == set(card["tags"]).intersection(BLOCK_TAGS)
                    ):
                        answers.append(
                            "Заменить " + row["card_id"] + " на " + card["id"] +
                            " («" + card["title"] + "»)"
                        )
                        break

    if len(answers) == 0:
        answers.append("Одной карточкой не исправить — нужна комбинация правок")

    return answers[:MAX_SUGGESTIONS]


if __name__ == "__main__":
    cards = load_cards()

    selected = [
        "dr-01", "dr-02", "dr-03", "dr-04", "dr-05", "dr-06",
        "trap-01", "trap-02", "trap-03", "trap-04", "dr-999"
    ]
    target = 22

    df, errors = make_table(selected, cards)

    print("Ошибки / отклонённые:")
    for e in errors:
        print(" -", e)

    print("\nТаблица сценария:")
    print(df.to_string(index=False))

    total, diff, status = count_time(df, target)
    print("\nСумма кодом:", total)
    print("Сумма pandas:", int(df["минуты"].sum()))
    print("Статус:", status)

    print("\nДопустимые правки:")
    for a in suggest_fix(df, cards, target):
        print(" -", a)

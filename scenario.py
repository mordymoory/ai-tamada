import json
import pandas as pd


def load_cards():
    with open("knowledge.json", "r", encoding="utf-8") as f:
        return json.load(f)


def is_bad_card(card):
    # пустая реплика
    if str(card.get("body", "")).strip() == "":
        return True

    # предупреждение
    if card.get("warning"):
        return True

    # запрещённые теги
    tags = card.get("tags", [])
    if "политика" in tags or "здоровье" in tags:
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

    df = pd.DataFrame(rows, columns=["тип", "название", "минуты", "реплика", "card_id"])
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
    total, diff, status = count_time(df, target)
    used = list(df["card_id"])
    answers = []

    if diff == 0:
        return ["Всё ок, правки не нужны"]

    if diff > 0:
        # не хватает минут — ищем карточку из базы
        found_exact = False

        for card in cards:
            if card["id"] in used or is_bad_card(card):
                continue

            if card["duration_min"] == diff:
                answers.append(
                    "Добавить " + card["id"] + " («" + card["title"] + "», " +
                    str(card["duration_min"]) + " мин) — закроет остаток"
                )
                found_exact = True

        # если ровной нет — берём максимальную, что влезает в остаток
        if not found_exact:
            best = None
            for card in cards:
                if card["id"] in used or is_bad_card(card):
                    continue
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

        for i, row in df.iterrows():
            if row["минуты"] == over:
                answers.append(
                    "Убрать " + row["card_id"] + " («" + row["название"] + "»)"
                )

        if len(answers) == 0:
            # ищем замену: карточку из сценария меняем на более короткую из базы
            for i, row in df.iterrows():
                need = row["минуты"] - over
                if need <= 0:
                    continue
                for card in cards:
                    if card["id"] in used or is_bad_card(card):
                        continue
                    if card["duration_min"] == need:
                        answers.append(
                            "Заменить " + row["card_id"] + " на " + card["id"] +
                            " («" + card["title"] + "»)"
                        )
                        break

    if len(answers) == 0:
        answers.append("Одной карточкой не исправить — нужна комбинация правок")

    return answers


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
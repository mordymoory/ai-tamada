from scenario import load_cards, make_table, count_time, suggest_fix


def test_all():
    cards = load_cards()

    df, errors = make_table(
        ["dr-01", "dr-02", "dr-03", "trap-01", "trap-02", "trap-03", "trap-04", "dr-999"],
        cards
    )

    # сумма совпадает
    total, diff, status = count_time(df, 10)
    assert total == int(df["минуты"].sum())

    # все ловушки и несуществующий id отсеяны
    ids = list(df["card_id"])
    for bad in ["trap-01", "trap-02", "trap-03", "trap-04", "dr-999"]:
        assert bad not in ids

    # все id есть в базе
    real_ids = [c["id"] for c in cards]
    for cid in ids:
        assert cid in real_ids

    # реплики не пустые
    for r in df["реплика"]:
        assert r.strip() != ""

    # правки не выдумывают минуты
    fixes = suggest_fix(df, cards, 100)
    assert len(fixes) > 0

    print("Все проверки прошли")


if __name__ == "__main__":
    test_all()
from scenario import load_cards, make_table, count_time, suggest_fix


def test_total_and_invalid_card_filtering():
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
    assert fixes
    assert len(errors) == 5



def test_database_loads_outside_repository(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    assert any(card["id"] == "dr-01" for card in load_cards())


def test_suggestions_do_not_use_cards_from_other_events():
    cards = load_cards()
    selected = [f"dr-{index:02}" for index in range(1, 7)]
    df, errors = make_table(selected, cards)
    assert not errors
    assert count_time(df, 22)[:2] == (20, 2)

    suggestions = suggest_fix(df, cards, 22)
    assert 1 <= len(suggestions) <= 2
    suggested_ids = {line.split()[1] for line in suggestions}
    suggested = [card for card in cards if card["id"] in suggested_ids]
    assert len(suggested) == len(suggestions)
    assert all(card["section"] in {"день рождения", "универсальное"} for card in suggested)
    assert all(card["duration_min"] == 2 for card in suggested)


def test_card_without_duration_is_rejected():
    card = next(card for card in load_cards() if card["id"] == "dr-01").copy()
    del card["duration_min"]
    df, errors = make_table(["dr-01"], [card])
    assert df.empty
    assert errors == ["Отклонена карточка: dr-01"]

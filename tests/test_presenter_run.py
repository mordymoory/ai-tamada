import json
from pathlib import Path

from streamlit.testing.v1 import AppTest

import event_reporting


def test_presenter_links_analysis_blocks_and_summary(tmp_path, monkeypatch):
    log = tmp_path / "ai_log.jsonl"
    original_analysis = event_reporting.log_analysis
    original_block = event_reporting.log_block_shown
    monkeypatch.setenv("GIGACHAT_TOKEN", "")
    monkeypatch.setattr(event_reporting, "LOG", log)
    monkeypatch.setattr(event_reporting, "log_analysis",
                        lambda *a, **k: original_analysis(*a, path=log, **k))
    monkeypatch.setattr(event_reporting, "log_block_shown",
                        lambda *a, **k: original_block(*a, path=log, **k))
    root = Path(__file__).resolve().parents[1]
    app = AppTest.from_file(str(root / "app.py"), default_timeout=10).run()
    app.text_area[0].set_value("Свадьба на 60 минут. Без алкоголя.")
    app.button[0].click().run()
    run = app.session_state["presenter_run"]
    cards = run.cards
    assert cards
    app.button(key="presenter_start").click().run()
    app.run()
    for _ in cards:
        app.button(key="presenter_next").click().run()
    app.run()
    assert not app.exception
    records = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
    assert [row["kind"] for row in records] == [
        "analysis", *(["block_shown"] * len(cards)), "summary"
    ]
    assert {row["run_id"] for row in records} == {run.run_id}
    assert [row["card_id"] for row in records[1:-1]] == [card["card_id"] for card in cards]
    assert records[-1]["source"] == "fallback"
    assert records[-1]["planned_minutes"] == 60
    assert records[-1]["actual_minutes"] == sum(card["duration_min"] for card in cards)

    app.text_area[0].set_value("Свадьба. Без алкоголя.")
    app.button[0].click().run()
    assert not app.exception
    assert "Сколько минут" in app.warning[0].value
    assert len(app.button) == 1
    last = json.loads(log.read_text(encoding="utf-8").splitlines()[-1])
    assert last["kind"] == "analysis"
    assert last["run_id"] != run.run_id

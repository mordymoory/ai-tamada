import json
from pathlib import Path

from streamlit.testing.v1 import AppTest

import event_reporting
from tests import constants as sample


def test_presenter_links_analysis_blocks_and_summary(tmp_path, monkeypatch):
    log = tmp_path / sample.JOURNAL_FILE
    original_analysis = event_reporting.log_analysis
    original_block = event_reporting.log_block_shown
    monkeypatch.setenv(sample.TOKEN_ENV, sample.EMPTY_TEXT)
    monkeypatch.setattr(event_reporting, sample.LOG_ATTR, log)
    monkeypatch.setattr(event_reporting, sample.LOG_ANALYSIS_ATTR,
                        lambda *a, **k: original_analysis(*a, path=log, **k))
    monkeypatch.setattr(event_reporting, sample.LOG_BLOCK_ATTR,
                        lambda *a, **k: original_block(*a, path=log, **k))
    root = Path(__file__).resolve().parents[1]
    app = AppTest.from_file(str(root / sample.APP_FILE), default_timeout=10).run()
    app.text_area[0].set_value(sample.WEDDING_60)
    app.button[0].click().run()
    run = app.session_state[sample.RUN_STATE]
    cards = run["rows"]
    assert cards
    app.button(key=sample.START_KEY).click().run()
    app.run()
    for _ in cards:
        app.button(key=sample.NEXT_KEY).click().run()
    app.run()
    assert not app.exception
    records = [json.loads(line) for line in log.read_text(encoding=sample.UTF8).splitlines()]
    assert [row[sample.KIND_KEY] for row in records] == [
        sample.ANALYSIS, *([sample.BLOCK_SHOWN] * len(cards)), sample.SUMMARY
    ]
    assert {row[sample.RUN_ID_KEY] for row in records} == {run["run_id"]}
    assert [row[sample.CARD_ID_KEY] for row in records[1:-1]] == [card[sample.CARD_ID_KEY] for card in cards]
    assert records[-1][sample.SOURCE_KEY] == sample.FALLBACK
    assert records[-1][sample.PLANNED_MINUTES_KEY] == 60
    assert records[-1][sample.ACTUAL_MINUTES_KEY] == sum(card[sample.DURATION_MIN_KEY] for card in cards)

    app.text_area[0].set_value(sample.WEDDING_NO_DURATION)
    app.button[0].click().run()
    assert not app.exception
    assert sample.ASK_DURATION in app.warning[0].value
    assert len(app.button) == 1
    last = json.loads(log.read_text(encoding=sample.UTF8).splitlines()[-1])
    assert last[sample.KIND_KEY] == sample.ANALYSIS
    assert last[sample.RUN_ID_KEY] != run["run_id"]

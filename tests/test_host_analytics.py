import csv
from datetime import date
from io import BytesIO

import pytest
from PIL import Image

from host_analytics import build_analytics, render_analytics, write_analytics


def _report(**kwargs):
    rows = [
        dict(card_id="replacement", title="Запасная; безопасная", section="вечеринка",
             status="completed", planned_minutes=8, actual_minutes=5),
        dict(card_id="skipped", title="Пропуск", section="пропущенный раздел",
             status="skipped", planned_minutes=3, actual_minutes=0),
        dict(card_id="played", title="Финал", section="квиз",
             status="completed", planned_minutes=2, actual_minutes=2),
    ]
    records = [
        {"kind": "analysis", "run_id": "a", "request": "secret request",
         "result": {"event_type": "квиз"}},
        {"kind": "analysis", "run_id": "a", "result": {"event_type": "квиз  "}},
        {"kind": "analysis", "run_id": "b", "result": {"event_type": "свадьба"}},
        {"kind": "analysis", "run_id": "a", "result": {}},
        {"kind": "block_shown", "run_id": "a", "result": {"event_type": "не считать"}},
        None,
    ]
    return build_analytics(planned_minutes=15, outcomes=rows, analysis_records=records,
                           cards=[{"section": "квиз"}, {"section": "база"}, {"section": "база"}], **kwargs)


def test_build_analytics_counts_outcomes_and_actual_requests():
    report = _report()
    assert report.actual_minutes == 7
    assert dict(report.cards_by_section) == {"квиз": 1, "база": 2}
    assert dict(report.requests_by_type) == {"квиз": 2, "свадьба": 1, "Не определён": 1}
    assert dict(_report(run_id="a").requests_by_type) == {"квиз": 2, "Не определён": 1}


def test_csv_utf8_and_png_exports(tmp_path):
    files = write_analytics(_report(run_id="a", report_date=date(2026, 12, 18)), tmp_path / "demo")
    assert set(files) == {
        "report.csv", "minutes-by-block.png",
        "cards-by-section.png", "requests-by-type.png",
    }
    raw = files["report.csv"].read_text(encoding="utf-8")
    assert "secret request" not in raw
    rows = list(csv.DictReader(raw.splitlines(), delimiter=";"))
    assert rows[0]["title"] == "Запасная; безопасная"
    assert rows[0]["card_id"] == "replacement"
    assert rows[1]["actual_minutes"] == "0"
    assert rows[3]["planned_minutes"] == "15"
    assert rows[3]["actual_minutes"] == "7"
    assert rows[3]["requests"] == "3"
    for name in set(files) - {"report.csv"}:
        with Image.open(files[name]) as image:
            assert image.format == "PNG"
            assert image.info["Creation Time"] == "2026-12-18"
            image.verify()


def test_empty_plots_and_invalid_skip():
    report = build_analytics(planned_minutes=0, outcomes=[], analysis_records=[])
    exports = render_analytics(report)
    with Image.open(BytesIO(exports["requests-by-type.png"])) as image:
        image.verify()
    bad = [dict(card_id="x", title="Пауза", section="a", status="skipped",
                planned_minutes=2, actual_minutes=1)]
    with pytest.raises(ValueError, match="skipped"):
        build_analytics(planned_minutes=2, outcomes=bad, analysis_records=[])

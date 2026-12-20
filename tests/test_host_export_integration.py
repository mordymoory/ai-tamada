"""Проверка итогового экспорта из тех же данных, что видит ведущий."""
import csv
import json
from pathlib import Path

import constants as const
import event_reporting
from event_analysis import analyze_event, load_config
import presenter_run as presenter
from scenario_preview import build_scenario


def test_replacement_and_skip_export_matches_metrics(tmp_path, monkeypatch):
    log = tmp_path / "host.jsonl"
    monkeypatch.setenv(const.TOKEN_ENV, "")
    monkeypatch.setattr(event_reporting, "LOG", log)
    initial_log = event_reporting.log_block_shown
    monkeypatch.setattr(event_reporting, "log_block_shown",
                        lambda *a, **k: initial_log(*a, **k, path=log))
    text = (Path(__file__).resolve().parents[1] / "examples/test_event_1.txt").read_text().strip()
    config = load_config()
    result = analyze_event(text, settings=config)
    event_reporting.log_analysis(text, result, path=log, run_id="control")
    rows, missing, extras, reserves = build_scenario(text, result.event_type, result.duration_min, config)
    session = presenter.new_session(rows, missing, extras, reserves, result, "control")
    assert presenter.start(session)
    assert presenter.replace(session) and session["offer_skip"]
    assert presenter.advance(session, skip=True)
    while session["remaining"] and not session["alternatives"].get(session["remaining"][0][const.ORDER]):
        assert presenter.advance(session)
    original = session["remaining"][0]
    assert presenter.replace(session) and not session["offer_skip"]
    replacement = session["remaining"][0]
    assert original[const.CARD_ID] != replacement[const.CARD_ID]
    assert original[const.SECTION] == replacement[const.SECTION]
    while session["remaining"]:
        assert presenter.advance(session)
    presenter.finish(session)
    files = presenter.save_report(session, tmp_path / "report")
    csv_path = files["program.csv"]
    with Path(csv_path).open(encoding="utf-8-sig", newline="") as stream:
        table = list(csv.DictReader(stream, delimiter=";"))
        assert list(table[0]) == ["order", "type", "title", "duration_min", "card_id", "say_text"]
        assert sum(int(row["duration_min"]) for row in table) == 20
    with files["report.csv"].open(encoding="utf-8", newline="") as stream:
        report = list(csv.DictReader(stream, delimiter=";"))
        changed = next(row for row in report if row["card_id"] == replacement[const.CARD_ID])
        assert (int(changed["planned_minutes"]), int(changed["actual_minutes"])) == (5, 3)
        total = next(row for row in report if row["record"] == "total")
        assert total["refused"] == total["unknown"] == "0"
        assert int(total["actual_minutes"]) == presenter.metrics(session)[1]
    assert len([name for name in files if name.endswith(".png")]) == 3
    assert all(path.read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
               for name, path in files.items() if name.endswith(".png"))
    assert sum(row["actual_minutes"] for row in session["outcomes"]) == presenter.metrics(session)[1]
    journal = [json.loads(line) for line in files["journal.jsonl"].read_text().splitlines()]
    assert "replacement_unavailable" in [row.get("action") for row in journal]
    assert "replacement" in [row.get("action") for row in journal]
    assert "skipped" in [row.get("action") for row in journal]
    assert journal[-1]["source"] == "fallback"
    assert sorted(dict(presenter.build_report(session).cards_by_section).values()) == [20, 21, 21, 21, 21]
    assert journal[0]["kind"] == const.ANALYSIS_KIND
    assert "request" not in journal[0] and "message" not in journal[0]["result"]
    assert text in log.read_text()
    assert presenter.start(session)
    assert session["outcomes"] == []
    while session["remaining"]:
        assert presenter.advance(session)
    presenter.finish(session)
    restarted = presenter.report_downloads(session)["journal.jsonl"].decode()
    second_attempt = [json.loads(line) for line in restarted.splitlines()]
    assert all(record.get("attempt") == 2 for record in second_attempt[1:])
    assert not any(record["kind"] == "host_action" for record in second_attempt)


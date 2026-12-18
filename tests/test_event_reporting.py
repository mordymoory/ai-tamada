"""Audit host actions and export only the requested run's sanitized records."""

import json
import stat

import pytest

import constants as const
from event_reporting import log_block_shown, log_host_action, read_run_journal


def test_host_actions_keep_their_source_and_hide_credentials(tmp_path):
    journal = tmp_path / "events.jsonl"
    log_host_action("refused", request="Bearer fake-bearer", response="Нет",
                    run_id="run-one", path=journal)
    log_host_action("replacement_unavailable", request="Заменить",
                    response="Нет запаса", card_id="c1", order=1,
                    run_id="run-one", path=journal)
    log_host_action("replacement", request="Заменить", response="Викторина",
                    card_id="c1", replacement_card_id="c2", order=1,
                    run_id="run-one", path=journal)
    log_block_shown("c2", 1, title="Викторина hidden-key", duration_min=5,
                    section="игра", source=const.FALLBACK, token="hidden-key",
                    run_id="run-one", path=journal)
    log_host_action("skipped", request="Пропустить", response="Пропущено",
                    run_id="run-one", path=journal)

    data = journal.read_text()
    rows = [json.loads(line) for line in data.splitlines()]
    assert "fake-bearer" not in data and "hidden-key" not in data
    assert [row["source"] for row in rows] == [
        const.REFUSED, const.FALLBACK, const.BASE, const.FALLBACK, const.BASE
    ]
    assert rows[2]["replacement_card_id"] == rows[3]["card_id"]
    assert rows[3]["duration_min"] == 5 and rows[3]["section"] == "игра"
    assert stat.S_IMODE(journal.stat().st_mode) == 0o600


def test_journal_export_scopes_run_and_skips_corrupt_lines(tmp_path):
    journal = tmp_path / "events.jsonl"
    assert read_run_journal("first", path=journal) == ""
    log_block_shown("one", 1, run_id="first", path=journal)
    log_block_shown("two", 1, run_id="second", path=journal)
    log_block_shown("unassigned", 1, path=journal)
    with journal.open("a", encoding="utf-8") as file:
        file.write('{"run_id":"first","authorization":"legacy-secret","api_key":"legacy-secret"}\n')
        file.write('{"run_id":"first","broken":NaN}\n')
        file.write('oops\n')
    export = read_run_journal("first", path=journal)
    assert export.endswith("\n")
    assert [json.loads(line) for line in export.splitlines()] == [
        json.loads(journal.read_text().splitlines()[0]), {"run_id": "first"}
    ]
    with pytest.raises(ValueError):
        read_run_journal("", path=journal)

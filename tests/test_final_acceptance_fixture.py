"""Приёмочная проверка двух баз в отдельных процессах без сети."""

import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "examples" / "acceptance-knowledge.json"
FIXTURE_HASH = FIXTURE.with_suffix(".sha256")
MAIN = ROOT / "data" / "knowledge.json"
MAIN_HASH = ROOT / "knowledge.sha256"
EVENT = ROOT / "examples" / "test_event_1.txt"
CARD_ID = re.compile(r"^\d+\. .* \[([^\[\]]+)\]$", re.M)
MAIN_IDS = [f"dr-{index:02}" for index in range(1, 7)]
FIXTURE_IDS = [f"ак-{index:02}" for index in range(1, 7)]


def run_scenario(base, checksum, log):
    """Запустить реальную точку входа, не подменяя загрузчик или подбор."""
    env = {
        **os.environ,
        "CONFIG_FILE": str(ROOT / "config.json"),
        "GIGACHAT_TOKEN": "",
        "GIGACHAT_TEMPERATURE": "0.0",
        "KNOWLEDGE_FILE": str(base),
        "HASH_FILE": str(checksum),
        "LOG_FILE": str(log),
        "PYTHONIOENCODING": "utf-8",
    }
    return subprocess.run(
        [sys.executable, str(ROOT / "tamada.py"), "--event", str(EVENT)],
        env=env, cwd=ROOT, capture_output=True, encoding="utf-8", timeout=15,
    )


def test_different_same_schema_base_changes_plan_and_keeps_canonical_file(tmp_path):
    before = MAIN.read_bytes()

    for name, base, checksum, expected_ids, expected_minutes in (
        ("основная", MAIN, MAIN_HASH, MAIN_IDS, 20),
        ("проверочная", FIXTURE, FIXTURE_HASH, FIXTURE_IDS, 18),
    ):
        for index in range(2):
            log = tmp_path / f"{name}-{index}.jsonl"
            run = run_scenario(base, checksum, log)
            assert run.returncode == 0, run.stderr
            assert CARD_ID.findall(run.stdout) == expected_ids
            assert f"По плану: 20 мин. В сценарии: {expected_minutes} мин." in run.stdout
            analysis = json.loads(log.read_text(encoding="utf-8").splitlines()[0])
            assert analysis["source"] == "fallback"

    assert MAIN.read_bytes() == before
    assert hashlib.sha256(before).hexdigest() == MAIN_HASH.read_text().split()[0]


def test_different_base_with_incorrect_hash_does_not_display_plan(tmp_path):
    run = run_scenario(FIXTURE, MAIN_HASH, tmp_path / "rejected.jsonl")
    assert run.returncode == 2
    assert "Не удалось загрузить базу карточек" in run.stderr
    assert not CARD_ID.findall(run.stdout)

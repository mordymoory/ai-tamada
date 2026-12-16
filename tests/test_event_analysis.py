import json

import pytest

from event_analysis import analyze_event, minutes_from_text
from event_reporting import log_analysis, log_block_shown, summarize
from tests import constants as sample


def test_normal_description_without_token():
    result = analyze_event(sample.BIRTHDAY_90, token=sample.EMPTY_TEXT)
    assert (result.status, result.event_type, result.duration_min, result.source) == (
        sample.READY, sample.BIRTHDAY, 90, sample.FALLBACK
    )
    assert result.constraints == (sample.NO_NOISE_CAPITAL,)


def test_no_minutes_even_if_model_guesses():
    def client(*args, **kwargs):
        return sample.MODEL_UNSUPPORTED_DURATION

    result = analyze_event(sample.WEDDING_NO_DURATION, token=sample.FAKE_TOKEN, client=client)
    assert result.status == sample.NEEDS_DURATION
    assert result.duration_min is None
    assert sample.ASK_DURATION in result.message


def test_refused_before_model():
    calls = []

    def client(*args, **kwargs):
        calls.append(True)
        return sample.EMPTY_JSON

    result = analyze_event(sample.FRAUD_AT_PARTY, token=sample.FAKE_TOKEN, client=client)
    assert (result.status, result.source) == (sample.REFUSED, sample.REFUSED)
    assert not calls


@pytest.mark.parametrize(sample.TIMEOUT_KEY, [True, False], ids=[sample.TIMEOUT_KEY, sample.BAD_JSON_CASE])
def test_model_timeout_and_bad_json_fall_back(timeout):
    def client(*args, **kwargs):
        if timeout:
            raise TimeoutError
        return sample.BROKEN_JSON

    result = analyze_event(sample.WEDDING_45_SENTENCE, token=sample.FAKE_TOKEN, client=client)
    assert (result.status, result.duration_min, result.source) == (sample.READY, 45, sample.FALLBACK)


def test_model_can_classify_without_inventing_constraints():
    def client(*args, **kwargs):
        return sample.ANNIVERSARY_JSON

    result = analyze_event(sample.ANNIVERSARY_DESCRIPTION, token=sample.FAKE_TOKEN, client=client)
    assert (result.event_type, result.source, result.constraints) == (sample.ANNIVERSARY, sample.BASE, (sample.NO_NOISE,))


def test_unknown_event():
    assert analyze_event(sample.PRINTER_QUERY, token=sample.EMPTY_TEXT).status == sample.UNKNOWN


@pytest.mark.parametrize(sample.TEXT_PARAM, [sample.DASH_RANGE, sample.EN_DASH_RANGE, sample.FRACTIONAL_HOURS, sample.ZERO_MINUTES, sample.CONFLICTING_DURATIONS])
def test_ambiguous_time_is_not_guessed(text):
    assert minutes_from_text(text) is None


def test_log_hides_token_and_distinguishes_block_shown(tmp_path, monkeypatch):
    monkeypatch.setenv(sample.TOKEN_ENV, sample.BEARER_TOKEN)
    path = tmp_path / sample.OUTPUT_DIR / sample.JOURNAL_FILE
    text = sample.WEDDING_WITH_BEARER
    log_analysis(text, analyze_event(text, token=sample.EMPTY_TEXT), path=path)
    log_block_shown(sample.FEST_CARD, 1, path=path)
    raw = path.read_text(encoding=sample.UTF8)
    assert sample.BEARER_TOKEN not in raw
    logs = [json.loads(line) for line in raw.splitlines()]
    assert [(row[sample.KIND_KEY], row[sample.SOURCE_KEY]) for row in logs] == [
        (sample.ANALYSIS, sample.FALLBACK), (sample.BLOCK_SHOWN, sample.BASE),
    ]


def test_summary_cannot_alter_totals():
    kwargs = dict(planned_minutes=60, actual_minutes=55, block_count=3)
    response = summarize(**kwargs, token=sample.FAKE_TOKEN, client=lambda *a, **kw: sample.REVERSED_SUMMARY_JSON)
    assert response.splitlines()[0] == sample.THREE_BLOCKS_SUMMARY
    response = summarize(**kwargs, token=sample.FAKE_TOKEN, client=lambda *a, **kw: sample.NUMERIC_SUMMARY_JSON)
    assert sample.INVALID_SUMMARY_TOTAL in response

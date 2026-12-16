"""Проверки стартовой команды."""

from pathlib import Path

import pytest

from tamada import main
from tests import constants as sample


def test_reads_example(monkeypatch, capsys):
    path = Path(__file__).resolve().parents[1] / sample.EXAMPLES_DIR / sample.EVENT_FILE
    monkeypatch.setenv(sample.TOKEN_ENV, sample.EMPTY_TEXT)
    monkeypatch.setattr(sample.CLI_LOG_ANALYSIS, lambda *args, **kwargs: None)

    assert main([sample.EVENT_ARG, str(path)]) == 0
    assert sample.DURATION_LABEL in capsys.readouterr().out


@pytest.mark.parametrize(
    (sample.CONTENTS_PARAM, sample.MESSAGE_PARAM),
    [(None, sample.READ_FAILURE), (sample.SPACES, sample.EMPTY_EVENT_ERROR)],
    ids=[sample.MISSING_FILE_CASE, sample.EMPTY_FILE_CASE],
)
def test_rejects_bad_event(tmp_path, capsys, contents, message):
    path = tmp_path / sample.EVENT_FILE
    if contents is not None:
        path.write_text(contents, encoding=sample.UTF8)

    with pytest.raises(SystemExit) as failure:
        main([sample.EVENT_ARG, str(path)])
    assert failure.value.code == 2
    assert message in capsys.readouterr().err.lower()

"""Проверки стартовой команды."""

from pathlib import Path

import pytest

from tamada import main


def test_reads_example(monkeypatch, capsys):
    path = Path(__file__).resolve().parents[1] / "examples" / "event.txt"
    monkeypatch.setenv("GIGACHAT_TOKEN", "")
    monkeypatch.setattr("tamada.log_analysis", lambda *args, **kwargs: None)

    assert main(["--event", str(path)]) == 0
    assert "Длительность:" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("contents", "message"),
    [(None, "не удалось прочитать"), ("   ", "описание события пустое")],
    ids=["missing-file", "empty-file"],
)
def test_rejects_bad_event(tmp_path, capsys, contents, message):
    path = tmp_path / "event.txt"
    if contents is not None:
        path.write_text(contents, encoding="utf-8")

    with pytest.raises(SystemExit) as failure:
        main(["--event", str(path)])
    assert failure.value.code == 2
    assert message in capsys.readouterr().err.lower()

# ИИ-тамада

Учебный проект: помощник ведущего на Python. Главный интерфейс — **Streamlit**. Консольная версия остаётся для проверки преподавателем. Сейчас обе версии принимают описание праздника и проверяют, что оно не пустое. Сценарий, база и GigaChat ещё не подключены.

## Как запустить

Нужен Python 3.11 или 3.12. Откройте терминал в папке проекта и создайте окружение:

```bash
python -m venv .venv
```

Активируйте его: на Windows PowerShell — `.venv\Scripts\Activate.ps1`, на macOS и Linux — `source .venv/bin/activate`. Затем установите библиотеки и запустите основной интерфейс:

```bash
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

Консольная версия и тесты:

```bash
python tamada.py --event examples/event.txt
python -m unittest discover -s tests -v
```

## Где что лежит

- `app.py` — экран Streamlit; `tamada.py` — консоль и общая проверка ввода.
- `config.json` — настройки. Токен держим только в переменной `GIGACHAT_TOKEN`.
- [`data/`](data/README.md) — здесь будет база карточек `knowledge.json`. Команда готовит её сама и фиксирует версию для контрольных прогонов.
- `examples/event.txt` — короткий пример для запуска. Два контрольных описания команда готовит отдельно.
- [ТЗ и роли команды](docs/spec.md).
- `tests/` — простые проверки; GitHub запускает их автоматически в pull request.

## Ближайшая цель

**18 декабря 2026 г.** показываем промежуточный результат. Дата финальной сдачи пока не указана. План и задачи: [спринт 1](https://github.com/mordymoory/ai-tamada/issues/7), [спринт 2](https://github.com/mordymoory/ai-tamada/issues/8).

Работаем в отдельных ветках. Изменения попадают в `main` через pull request после одного одобрения и зелёной проверки `tests`.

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
- `data/` — сюда кладём неизменённую базу преподавателя, если он разрешил публикацию. В репозитории её пока нет.
- `examples/event.txt` — учебный пример, не контрольный файл преподавателя.
- [ТЗ и роли команды](docs/spec.md).
- `tests/` — простые проверки; GitHub запускает их автоматически в pull request.

Работаем в отдельных ветках. Изменения попадают в `main` через pull request после одного одобрения и зелёной проверки `tests`.

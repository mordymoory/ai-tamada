"""Тексты интерфейса, сообщений консоли и ошибок."""

# Интерфейс
# Где используется: app.py
DATABASE_ERROR = "Не удалось загрузить базу карточек. Проверьте файлы KNOWLEDGE_FILE и HASH_FILE."
NO_MATCH_HINT = "{}. Попробуйте уточнить описание праздника."
PREVIEW_TITLE = "Предварительный сценарий"
TIME_COMPARISON = "По плану: **{} мин.** · В сценарии: **{} мин.**"
OVER_PLAN = "Сценарий длиннее плана на {} мин."
UNDER_PLAN = "До запланированного времени осталось {} мин."
MISSING_BLOCKS = "Нет карточек с указанным временем для блоков: {}."
HOST_HINTS = "Подсказки ведущему"
CARD_HEADING = "{}. {} ({})"
PREVIEW_NOTE = "Подборка подходит для детей и не требует алкоголя, музыки или микрофона. Сверьте карточки с остальными пожеланиями перед праздником."
PRESENTER_TITLE = "Режим ведущего"
BLOCK_PROGRESS = "Блок {} из {} · {} мин."
NEXT_BUTTON = "Далее"
SUMMARY_SAVE_ERROR = "Не удалось записать сводку в журнал."
START_BUTTON = "Начать показ"
INTRO = "Соберите сценарий праздника из готовых карточек."
EVENT_LABEL = "Описание праздника"
EVENT_EXAMPLE = "Семейный день рождения на 20 минут. Будут дети. Без музыки."
EVENT_HELP = "Укажите, что за праздник, сколько есть времени и какие есть ограничения."
SUBMIT_BUTTON = "Собрать сценарий"
EMPTY_DESCRIPTION = "Добавьте описание праздника: например, «День рождения на 20 минут»."
BUILDING = "Подбираем сценарий…"
CONFIG_LOAD_ERROR = "Не удалось прочитать настройки проекта. Проверьте CONFIG_FILE."
EVENT_HEADING = "Тип праздника: **{}**."

# Настройки
# Где используется: config.py
CONFIG_NOT_OBJECT = "В файле настроек ожидается объект с настройками."
INVALID_NUMBER = "Проверьте {} в окружении и .env или {} в файле настроек."
MISSING_MODEL = "Укажите GIGACHAT_MODEL или ai_model в файле настроек."

# Разбор события и GigaChat
# Где используется: event_analysis.py
MODEL_BUSY = "Model busy"
WORKER_FAILED = "Model worker could not start"
MODEL_TIMEOUT = "Model deadline reached"
INVALID_CONTENT = "Invalid model content"
EMPTY_EVENT = "Описание события пустое."
REFUSAL = "Не могу помочь с таким запросом."
UNKNOWN_TYPE = "Unknown event type"
INVALID_CONSTRAINTS = "Expected constraints list"
UNKNOWN_EVENT = "Опиши мероприятие и его длительность. Например: «Свадьба на 90 минут»."
ASK_DURATION = "Сколько минут будет длиться праздник? Укажи одно число, например «90 минут»."
EVENT_DETAILS = "Тип: {}. Длительность: {} мин."

# Журнал и сводка
# Где используется: event_reporting.py
INVALID_SOURCE = "Invalid source"
INVALID_CARD_ID = "Expected a card id"
INVALID_ORDER = "Expected a positive block index"
INVALID_TOTALS = "Expected non-negative integer totals"
DURATION_SUMMARY = "По плану {} мин., в сценарии {} мин."
BLOCKS_SUMMARY = "Блоков в сценарии: {}."

# Карточки и поиск
# Где используется: knowledge.py
FILE_MISSING = "{}: файл не найден ({})."
READ_ERROR = "{}: не удалось прочитать файл ({})."
INVALID_ENCODING = "{}: ожидается кодировка UTF-8."
INVALID_JSON = "{}: некорректный JSON (строка {}, столбец {})."
CARD_NOT_OBJECT = "Карточка №{}: ожидается объект JSON."
CARD_LABEL = "Карточка №{}"
INVALID_FIELD = "{}: неверное или отсутствующее поле {}."
INVALID_TYPE = "{}: неизвестный type {!r}."
INVALID_TAGS = "{}: tags должен быть списком непустых строк."
INVALID_DURATION = "{}: duration_min должен быть целым числом > 0."
INVALID_WARNING = "{}: warning должен быть строкой."
DUPLICATE_ID = "{}: повторяется id {!r}."
DATABASE_LABEL = "База карточек"
INVALID_HASH = "Ожидаемый SHA-256 должен содержать 64 шестнадцатеричных знака."
HASH_MISMATCH = "SHA-256 не совпадает. База отличается от зафиксированной."
DATABASE_NOT_LIST = "База карточек: в корне JSON должен быть массив."
INVALID_WEIGHT = "Конфигурация: неверное числовое значение {}."
ZERO_WEIGHTS = "Конфигурация: хотя бы один вес должен быть больше нуля."
INVALID_THRESHOLD = "Конфигурация: relevance_threshold должен быть от 0 до 1."

# Режим ведущего
# Где используется: presenter_run.py
UNFINISHED_RUN = "Presenter run is not finished"

# Консоль
# Где используется: tamada.py
CLI_DESCRIPTION = "ИИ-тамада: разбор описания праздника."
EVENT_HELP_CLI = "Описание в UTF-8"
EVENT_READ_ERROR = "Не удалось прочитать описание события в кодировке UTF-8."
CONFIG_READ_ERROR = "Не удалось прочитать файл настроек. Проверьте CONFIG_FILE."

# Предложения по длительности
# Где используется: app.py
SHORTEN_BLOCK = "Вариант: сократить программу, убрав «{}» ({}). Это освободит {} мин."
ADD_BLOCK = "Вариант: добавить «{}» ({}) на {} мин."
NO_EXTRA_BLOCKS = "Подходящих дополнительных карточек на оставшееся время нет."

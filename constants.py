"""Общие константы приложения, сгруппированные по назначению."""

from pathlib import Path
import re

# Файлы проекта
# Где используется: config.py, event_analysis.py, event_reporting.py, knowledge.py,
# presenter_run.py, scenario_preview.py, tamada.py
ROOT = Path(__file__).resolve().parent
DEFAULT_CONFIG = ROOT / "config.json"
ENV_FILE = ROOT / ".env"
DEFAULT_KNOWLEDGE_FILE = ROOT / "data" / "knowledge.json"
DEFAULT_HASH_FILE = ROOT / "knowledge.sha256"
DEFAULT_LOG = ROOT / "output" / "ai_log.jsonl"
EMPTY_TEXT = ""
TEXT_ENCODING = "utf-8"
INPUT_ENCODING = "utf-8-sig"

# Ограничения запросов к GigaChat
# Где используется: config.py, event_analysis.py
API = "https://api.giga.chat/v1/chat/completions"
AI_MODEL = "ai_model"
AI_TEMPERATURE = "ai_temperature"
AI_MAX_TOKENS = "ai_max_tokens"
TIMEOUT_SEC = "timeout_sec"
TOKEN_ENV = "GIGACHAT_TOKEN"
MIN_TEMPERATURE = 0
MAX_TEMPERATURE = 2
MIN_TOKEN_LIMIT = 1
MIN_TIMEOUT_SECONDS = 1
MAX_TIMEOUT_SECONDS = 15
MAX_PARALLEL_REQUESTS = 4
MIN_DEADLINE_SECONDS = 0.01

# Разбор описания
# Где используется: app.py, event_analysis.py, event_reporting.py, presenter_run.py, tamada.py
MINUTES_PER_HOUR = 60
MAX_EVENT_MINUTES = 24 * MINUTES_PER_HOUR
READY = "ready"
NEEDS_DURATION = "needs_duration"
UNKNOWN = "unknown"
REFUSED = "refused"
BASE = "base"
FALLBACK = "fallback"
SOURCES = {BASE, UNKNOWN, REFUSED, FALLBACK}
DURATION = re.compile(
    r"(?<![\w.,+\-])(?:(?P<hours>\d{1,4}(?:[.,]\d{1,3})?)\s*(?:час(?:а|ов)?|ч\.?)"
    r"(?:\s*(?P<extra_minutes>\d{1,3})\s*(?:минут\w*|мин\.?)\b|\b)"
    r"|(?P<minutes>\d{1,4})\s*(?:минут\w*|мин\.?)\b"
    r"|(?P<one_hour>на\s+час)\b|(?P<hour_and_half>полтора\s+часа)\b)", re.I
)
CLOCK_PREFIX = re.compile(r"\b(?:в|к)\s+$", re.I)
HOURS_GROUP = "hours"
ONE_HOUR_GROUP = "one_hour"
HOUR_AND_HALF_GROUP = "hour_and_half"
EXTRA_MINUTES_GROUP = "extra_minutes"
MINUTES_GROUP = "minutes"
LIMIT = re.compile(
    r'(?:\b(?:без|кроме|не использовать|не предлагать|нельзя)\s+[^.!?;\n,]+'
    r'|(?:^|(?<=[.!?;\n,]))\s*[^.!?;\n,]{1,100}?\b(?:не будет|нет|запрещено)\b[^.!?;\n,]*)',
    re.I,
)

# Поиск и предпросмотр
# Где используется: app.py, event_analysis.py, knowledge.py, scenario_preview.py
MAX_CARDS_PER_BLOCK = 3
MAX_RELEVANCE = 1
MIN_CARD_MINUTES = 1
MAX_SEARCH_WEIGHT = 1_000_000_000
SEARCH_KEYS = ("tag_weight", "title_weight", "body_weight", "relevance_threshold")
RESERVE_TYPE = "запасной"
MUSIC_TAG = "нужна музыка"
DIRECT_BLOCK_TYPES = {"конкурс", "тост"}
BLOCKS = ("встреча", "тост", "конкурс", "перерыв", "танец", "финал")
TYPES = {*DIRECT_BLOCK_TYPES, "подводка", RESERVE_TYPE}
UNIVERSAL = "универсальное"
NO_RESULTS = "В моей базе такого нет"
STOP_WORDS = {
    "а", "без", "бы", "в", "во", "для", "до", "и", "из", "или", "к",
    "как", "за", "на", "не", "но", "о", "об", "от", "по", "при", "про",
    "с", "со", "у", "это", "есть", "нужно", "можно", "найди", "покажи",
    *BLOCKS,
}
# Безопасный набор по умолчанию: например, даже если разбор не заметил «Будут дети».
PREVIEW_TAGS = ("дети", "без алкоголя", "без пошлости", "без микрофона", "без музыки")

# Поля карточек и сценария
# Где используется: app.py, knowledge.py, presenter_run.py, scenario_preview.py
ID = "id"
SECTION = "section"
BODY = "body"
TAGS = "tags"
WARNING = "warning"
CARD_ID = "card_id"
DURATION_MIN = "duration_min"
TITLE = "title"
SAY_TEXT = "say_text"
ORDER = "order"
TYPE = "type"
REQUIRED_CARD_FIELDS = (ID, TYPE, SECTION, TITLE, BODY)
PREVIEW_COLUMNS = {
    ORDER: "№",
    CARD_ID: "card_id",
    TYPE: "Тип",
    TITLE: "Название",
    DURATION_MIN: "Минуты",
    SAY_TEXT: "Реплика",
}
MAX_ADJUSTMENTS = 2

# Интерфейс и журнал
# Где используется: app.py, event_reporting.py, tamada.py
APP_TITLE = "ИИ-тамада"
RUN_STATE = "presenter_run"
LOG_UNAVAILABLE = "Локальный журнал недоступен."
CONSTRAINTS_LABEL = "Ограничения: "
REDACTED = "[скрыто]"

# Интерфейс
# Где используется: app.py, prompts.py, tamada.py
LIST_SEPARATOR = ", "
NEXT_KEY = "presenter_next"
START_KEY = "presenter_start"
EVENT_FORM = "event_form"
PRIMARY_BUTTON = "primary"
CONSTRAINT_SEPARATOR = "; "
EXIT_SUCCESS = 0
MAIN_MODULE = "__main__"

# Настройки
# Где используется: config.py
CONFIG_ENV = "CONFIG_FILE"
KNOWLEDGE_ENV = "KNOWLEDGE_FILE"
HASH_ENV = "HASH_FILE"
LOG_ENV = "LOG_FILE"
MODEL_ENV = "GIGACHAT_MODEL"
TEMPERATURE_ENV = "GIGACHAT_TEMPERATURE"
MAX_TOKENS_ENV = "GIGACHAT_MAX_TOKENS"
TIMEOUT_ENV = "GIGACHAT_TIMEOUT_SECONDS"

# Разбор события и GigaChat
# Где используется: event_analysis.py, event_reporting.py, prompts.py, text_normalization.py
SPACE = " "
LETTER_YO = "ё"
LETTER_E = "е"
WORD_START = r"(?<!\w)"
WORD_END = r"(?!\w)"
RANGE_PREFIX = r"\d\s*[-–—]\s*$"
RANGE_SEPARATOR = re.compile(r"\s*[-–—]\s*")
MODEL_KEY = "model"
TEMPERATURE_KEY = "temperature"
MAX_TOKENS_KEY = "max_tokens"
MESSAGES_KEY = "messages"
AUTHORIZATION = "Authorization"
BEARER_FORMAT = "Bearer {}"
CONTENT_TYPE = "Content-Type"
JSON_MIME = "application/json"
POST_METHOD = "POST"
CHOICES_KEY = "choices"
MESSAGE_KEY = "message"
CONTENT_KEY = "content"
FORBIDDEN_WORDS = "forbidden_words"
KEYWORD_MAP = "keyword_fallback_map"
GENERAL_WORDS = "general_event_words"
SECTIONS = "sections"
JSON_FENCE = r"^\x60{3}(?:json)?\s*|\s*\x60{3}$"
EVENT_TYPE = "event_type"
CONSTRAINTS = "constraints"

# Журнал и сводка
# Где используется: event_reporting.py
FIRST_GROUP = r"\1"
HYPHEN = "-"
UNDERSCORE = "_"
TIME_KEY = "time"
KIND_KEY = "kind"
SOURCE_KEY = "source"
APPEND_MODE = "a"
NEWLINE = "\n"
ANALYSIS_KIND = "analysis"
BLOCK_SHOWN_KIND = "block_shown"
DURATION_FACT = "duration"
BLOCKS_FACT = "blocks"
SUMMARY_KIND = "summary"

# Карточки и поиск
# Где используется: knowledge.py
WORD_PATTERN = r"[^\W_]+"
SHA256_PATTERN = "[a-f0-9]{64}"

# Режим ведущего
# Где используется: app.py, event_reporting.py, presenter_run.py, scenario_preview.py
BEFORE_FIRST_CARD = -1
FIRST_BLOCK_NUMBER = 1
PLANNED_MINUTES = "planned_minutes"
ACTUAL_MINUTES = "actual_minutes"
BLOCK_COUNT = "block_count"
RUN_ID = "run_id"

# Сообщения модели
# Где используется: prompts.py
ROLE_KEY = "role"
SYSTEM_ROLE = "system"
USER_ROLE = "user"

# Консоль
# Где используется: tamada.py
EVENT_OPTION = "--event"
CLI_LOG_FORMAT = "%(message)s"

# Маскирование секретов в журнале
# Где используется: event_reporting.py
AUTH_VALUE = re.compile(r"(?i)\bBearer\s+[^\s,;\"']+", re.UNICODE)
SECRET_VALUE = re.compile(
    r"(?i)(\b(?:gigachat_token|access_token|refresh_token|api[_-]?key|password|token)"
    r"\s*[:=]\s*)(?:\"[^\"]*\"|'[^']*'|[^\s,;]+)"
)
SECRET_KEYS = {"token", "authorization", "password", "api_key", "access_token",
                "refresh_token", "gigachat_token", "secret", "credentials"}

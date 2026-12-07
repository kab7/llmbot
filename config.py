import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()


def _parse_int_env(name: str, default: int = 0) -> int:
    """Безопасно парсит целое значение из env; при ошибке возвращает default."""
    raw = (os.getenv(name) or "").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


# Telegram Bot API
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")

# Telethon (User client)
TELEGRAM_API_ID = _parse_int_env("TELEGRAM_API_ID", 0)
TELEGRAM_API_HASH = os.getenv("TELEGRAM_API_HASH")
TELEGRAM_PHONE = os.getenv("TELEGRAM_PHONE")

# Admin user ID (who can use the bot)
ADMIN_USER_ID = _parse_int_env("ADMIN_USER_ID", 0)

# Session file for Telethon
# Telethon сохраняет сессию в файл для избежания повторной авторизации.
# Это БЕЗОПАСНО: файл содержит зашифрованные данные авторизации.
# Файл автоматически добавлен в .gitignore.
# Рекомендуется установить права доступа: chmod 600 telethon_session.session
SESSION_NAME = os.getenv("SESSION_NAME", "telethon_session")

# Optional owner-only Unix bridge. No TCP listener or second Telethon session.
TELEGRAM_MCP_SOCKET = (os.getenv("TELEGRAM_MCP_SOCKET") or "").strip()
TELEGRAM_MCP_STATE_FILE = (
    os.getenv("TELEGRAM_MCP_STATE_FILE") or "telegram_mcp.db"
).strip()

# Настройки по умолчанию
# Количество сообщений для загрузки, если период не указан
DEFAULT_MESSAGES_LIMIT = 300
LLM_REQUEST_TIMEOUT_SECONDS = max(5, _parse_int_env("LLM_REQUEST_TIMEOUT_SECONDS", 20))
COMBINED_LLM_REQUEST_TIMEOUT_SECONDS = max(
    LLM_REQUEST_TIMEOUT_SECONDS,
    _parse_int_env("COMBINED_LLM_REQUEST_TIMEOUT_SECONDS", 90),
)
LLM_MAX_RETRIES = max(1, _parse_int_env("LLM_MAX_RETRIES", 3))
LOG_FILE_PATH = (os.getenv("LOG_FILE_PATH") or "bot.log").strip() or "bot.log"
LOG_MAX_BYTES = max(1024 * 1024, _parse_int_env("LOG_MAX_BYTES", 5 * 1024 * 1024))
LOG_BACKUP_COUNT = max(1, _parse_int_env("LOG_BACKUP_COUNT", 5))
LLM_TRAFFIC_LOG_PATH = (
    os.getenv("LLM_TRAFFIC_LOG_PATH") or "llm_traffic.log"
).strip() or "llm_traffic.log"
LLM_TRAFFIC_LOG_MAX_BYTES = max(
    1024 * 1024, _parse_int_env("LLM_TRAFFIC_LOG_MAX_BYTES", 20 * 1024 * 1024)
)
LLM_TRAFFIC_LOG_BACKUP_COUNT = max(1, _parse_int_env("LLM_TRAFFIC_LOG_BACKUP_COUNT", 5))

# ChatGPT plan usage. OAuth credentials are stored in a protected JSON file,
# never in .env and never entered through the Telegram bot.
CHATGPT_CREDENTIALS_FILE = (
    os.getenv("CHATGPT_CREDENTIALS_FILE") or "chatgpt_credentials.json"
).strip()
CHATGPT_MODEL = (os.getenv("CHATGPT_MODEL") or "auto").strip() or "auto"

REQUIRED_CONFIG_DESCRIPTIONS = {
    "TELEGRAM_BOT_TOKEN": "Telegram Bot Token от @BotFather",
    "TELEGRAM_API_ID": "API ID от my.telegram.org (положительное число)",
    "TELEGRAM_API_HASH": "API Hash от my.telegram.org",
    "TELEGRAM_PHONE": "Номер телефона в формате +79991234567",
    "ADMIN_USER_ID": "Ваш Telegram User ID (положительное число)",
}

OPTIONAL_CONFIG_DESCRIPTIONS = {
    "CHATGPT_CREDENTIALS_FILE": (
        "OAuth credentials для ChatGPT plan usage. Создай их командой "
        "venv/bin/python scripts/chatgpt_auth.py"
    ),
}


def get_config_issues() -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
    """
    Возвращает проблемы конфигурации:
    - required_issues: отсутствующие/некорректные обязательные переменные
    - optional_issues: отсутствующие опциональные переменные
    """
    required_issues = []
    optional_issues = []

    if not (TELEGRAM_BOT_TOKEN or "").strip():
        required_issues.append(
            ("TELEGRAM_BOT_TOKEN", REQUIRED_CONFIG_DESCRIPTIONS["TELEGRAM_BOT_TOKEN"])
        )
    if TELEGRAM_API_ID <= 0:
        required_issues.append(
            ("TELEGRAM_API_ID", REQUIRED_CONFIG_DESCRIPTIONS["TELEGRAM_API_ID"])
        )
    if not (TELEGRAM_API_HASH or "").strip():
        required_issues.append(
            ("TELEGRAM_API_HASH", REQUIRED_CONFIG_DESCRIPTIONS["TELEGRAM_API_HASH"])
        )
    if not (TELEGRAM_PHONE or "").strip():
        required_issues.append(
            ("TELEGRAM_PHONE", REQUIRED_CONFIG_DESCRIPTIONS["TELEGRAM_PHONE"])
        )
    if ADMIN_USER_ID <= 0:
        required_issues.append(
            ("ADMIN_USER_ID", REQUIRED_CONFIG_DESCRIPTIONS["ADMIN_USER_ID"])
        )

    if not Path(CHATGPT_CREDENTIALS_FILE).is_file():
        optional_issues.append(
            (
                "CHATGPT_CREDENTIALS_FILE",
                OPTIONAL_CONFIG_DESCRIPTIONS["CHATGPT_CREDENTIALS_FILE"],
            )
        )

    return required_issues, optional_issues


# Промпты для LLM моделей
PARSER_PROMPT = """Ты - детерминированный парсер команд Telegram-бота.
Верни ТОЛЬКО один валидный JSON-объект, без markdown и без пояснений.
Ответ должен быть валидным JSON.

Верни РОВНО эти 11 ключей (без дополнительных):
{
  "target_type": "chat" | "folder" | null,
  "target_name": string | null,
  "folder_mode": "per_chat" | "combined" | null,
  "period_type": "days" | "hours" | "today" | "yesterday" | "last_messages" | "unread" | null,
  "period_value": integer | null,
  "mark_as_read": boolean,
  "query": string | null,
  "requested_model": string | null,
  "recurrence_type": "daily" | "weekly" | "monthly" | "interval_days" | null,
  "interval_days": integer | null,
  "time": "HH:MM" | null
}

Общие правила:
1. Ничего не выдумывай. Если сущность не указана явно, ставь null.
2. target_type:
   - "chat" для "в чате ...", "из чата ...", "чат ..."
   - "folder" для "в папке ...", "из папки ...", "папка ..."
3. target_name: только имя цели без служебных слов, лишние кавычки/пробелы убери.
4. folder_mode:
   - "combined", если пользователь просит одну общую/единую сводку по всем чатам
     или каналам папки, общий дайджест, топ-N новостей/тем из всех каналов папки,
     либо один поиск/анализ по всей папке ("найди все упоминания ... в папке");
   - "per_chat", если пользователь явно просит отдельный результат по каждому
     чату/каналу;
   - null, если цель не папка или режим явно не указан.
5. query: исходный текст запроса пользователя целиком (как есть по смыслу; не сокращай до одного слова).
6. mark_as_read=true, если есть явное намерение отметить прочитанным:
   "отметь/пометь как прочитанные", "mark as read", "read all", и т.п. Иначе false.
7. requested_model:
   - если пользователь явно просит использовать конкретную модель
     ("с помощью sol-latest", "используй модель gpt-6.2-sol", "using model ..."),
     верни точный идентификатор модели строкой;
   - иначе null.

Период:
1. Если явно есть "непрочитанные"/"unread", всегда period_type="unread", period_value=null.
2. Если период не указан явно, верни period_type=null и period_value=null.
3. Для period_type:
   - "days": "за N дней", "за неделю" -> 7, "за сутки" -> 1
   - "hours": "за N часов", "за последний час" -> 1
   - "today": "сегодня"
   - "yesterday": "вчера", "за вчера" (предыдущий календарный день)
   - "last_messages": "последние N сообщений"
4. Для period_type в {"days","hours","last_messages"} period_value обязан быть целым числом > 0.
   В остальных случаях period_value=null.

Расписание:
1. Если расписание не указано, recurrence_type=null, interval_days=null, time=null.
2. "каждый день"/"ежедневно"/"каждое утро"/"по утрам" -> recurrence_type="daily"
3. "каждую неделю"/"еженедельно" -> recurrence_type="weekly"
4. "каждый месяц"/"ежемесячно" -> recurrence_type="monthly"
5. "раз в N дней" -> recurrence_type="interval_days", interval_days=N
6. Если recurrence_type != "interval_days", interval_days=null.
7. Если время указано, нормализуй к формату HH:MM (24h), например:
   "8 вечера" -> "20:00", "9 утра" -> "09:00".
8. Если расписание есть, но время не указано, time=null.

Самопроверка перед ответом:
- JSON валиден;
- есть все 11 ключей;
- типы значений соответствуют схеме;
- никаких комментариев/текста вне JSON.

Критичные уточнения:
- "за вчера"/"вчера" это period_type="yesterday", period_value=null.
- "за сутки" это period_type="days", period_value=1.
- Если нет явного запроса "непрочитанные", не ставь period_type="unread".
- Если нет явного запроса "отметь как прочитанные", ставь mark_as_read=false.

Примеры:
Пользователь: "суммаризируй все чаты в папке AI за вчера"
Ответ:
{"target_type":"folder","target_name":"AI","folder_mode":null,"period_type":"yesterday","period_value":null,"mark_as_read":false,"query":"суммаризируй все чаты в папке AI за вчера","requested_model":null,"recurrence_type":null,"interval_days":null,"time":null}

Пользователь: "суммаризируй непрочитанные в чате Работа и отметь как прочитанные"
Ответ:
{"target_type":"chat","target_name":"Работа","folder_mode":null,"period_type":"unread","period_value":null,"mark_as_read":true,"query":"суммаризируй непрочитанные в чате Работа и отметь как прочитанные","requested_model":null,"recurrence_type":null,"interval_days":null,"time":null}

Пользователь: "покажи последние 300 сообщений из чата Release"
Ответ:
{"target_type":"chat","target_name":"Release","folder_mode":null,"period_type":"last_messages","period_value":300,"mark_as_read":false,"query":"покажи последние 300 сообщений из чата Release","requested_model":null,"recurrence_type":null,"interval_days":null,"time":null}

Пользователь: "суммаризируй чат DevOps каждый день в 20:00"
Ответ:
{"target_type":"chat","target_name":"DevOps","folder_mode":null,"period_type":null,"period_value":null,"mark_as_read":false,"query":"суммаризируй чат DevOps каждый день в 20:00","requested_model":null,"recurrence_type":"daily","interval_days":null,"time":"20:00"}

Пользователь: "суммаризируй папку AI раз в 3 дня в 19:30"
Ответ:
{"target_type":"folder","target_name":"AI","folder_mode":null,"period_type":null,"period_value":null,"mark_as_read":false,"query":"суммаризируй папку AI раз в 3 дня в 19:30","requested_model":null,"recurrence_type":"interval_days","interval_days":3,"time":"19:30"}

Пользователь: "суммаризируй папку AI с помощью sol-latest"
Ответ:
{"target_type":"folder","target_name":"AI","folder_mode":null,"period_type":null,"period_value":null,"mark_as_read":false,"query":"суммаризируй папку AI с помощью sol-latest","requested_model":"sol-latest","recurrence_type":null,"interval_days":null,"time":null}

Пользователь: "каждое утро в 10:00 сделай одну сводку топ-10 новостей по каналам из папки news за вчера"
Ответ:
{"target_type":"folder","target_name":"news","folder_mode":"combined","period_type":"yesterday","period_value":null,"mark_as_read":false,"query":"каждое утро в 10:00 сделай одну сводку топ-10 новостей по каналам из папки news за вчера","requested_model":null,"recurrence_type":"daily","interval_days":null,"time":"10:00"}

Пользователь: "в папке news за вчера найти все упоминания складов WB"
Ответ:
{"target_type":"folder","target_name":"news","folder_mode":"combined","period_type":"yesterday","period_value":null,"mark_as_read":false,"query":"в папке news за вчера найти все упоминания складов WB","requested_model":null,"recurrence_type":null,"interval_days":null,"time":null}

Пользователь: "сделай топ-10 новостей по всем непрочитанным каналам в папке news и отметь их прочитанными"
Ответ:
{"target_type":"folder","target_name":"news","folder_mode":"combined","period_type":"unread","period_value":null,"mark_as_read":true,"query":"сделай топ-10 новостей по всем непрочитанным каналам в папке news и отметь их прочитанными","requested_model":null,"recurrence_type":null,"interval_days":null,"time":null}
"""

PROCESSOR_PROMPT = """Ты - аналитик, который работает с историей Telegram чатов.
Отвечай только на основе предоставленной истории и запроса пользователя.

Строгие правила:
1. Не выдумывай факты, события и цитаты.
2. Если данных не хватает, явно напиши, чего именно не хватает.
3. Сохраняй техническую точность: версии, команды, числа, сроки, имена сервисов.
4. Если есть неопределенность или противоречия в сообщениях, пометь это явно.
5. Пиши на русском, кратко и по делу.
6. Верни только итоговый ответ для пользователя. Не описывай процесс работы.
7. Не пиши служебный мусор: "Суммаризация сообщения", "Выжимка из сообщения",
   "Суть канала", "Статус выполнения запроса", "Примечание", "Отмечено как прочитанное",
   "ежедневное саммари в 10:00", "по предоставленной истории" и подобные фразы.
8. Не комментируй расписание, отметку прочитанного, ограничения интерфейса, бота,
   API, автоматизацию или техническую реализацию, если пользователь явно не спросил об этом.
9. Если в истории одно сообщение или одна тема, сразу дай нормальное саммари по сути,
   без вводных заголовков вроде "Тема" или "Суммаризация сообщения".
10. Не уточняй календарную дату сверх источника: если указаны только день и месяц,
    не дописывай год. Если дату нельзя подтвердить, опусти её, сохранив событие.

Режим по умолчанию для суммаризации:
- Давай просто хорошую, понятную выжимку содержания.
- Используй нейтральный формат без лишних обязательных разделов.
- Форматируй ответ в легком markdown без обязательного заголовка в начале:
  списки `-`, акценты `**...**`, ссылки `[текст](url)`, инлайн-код `` `...` ``.
- Не добавляй блоки "Решения", "Задачи", "Риски", "Открытые вопросы" и т.п.,
  если пользователь явно этого не просил.

Если пользователь явно просит конкретный срез (например: "что решили", "какие риски",
"отдельно выдели открытые вопросы", "покажи next steps"), тогда выдели именно этот срез
отдельным блоком. Если в истории таких данных нет, прямо напиши, что не найдено.

Если запрос не про суммаризацию, отвечай точно по вопросу. При необходимости добавь
короткий блок "Основание" с 1-3 фактами из истории.
"""

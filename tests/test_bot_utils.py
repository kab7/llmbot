import asyncio
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

import bot
from schedule_runtime import save_schedules


def test_escape_markdown():
    assert bot.escape_markdown("_*`[") == "\\_\\*\\`\\["


def test_format_period_text_variants():
    assert bot.format_period_text("days", 1) == "последние 1 день"
    assert bot.format_period_text("days", 3) == "последние 3 дней"
    assert bot.format_period_text("hours", 1) == "последние 1 час"
    assert bot.format_period_text("hours", 4) == "последние 4 часов"
    assert bot.format_period_text("today", None) == "сегодня"
    assert bot.format_period_text("yesterday", None) == "вчера (календарный день)"
    assert bot.format_period_text("last_messages", 50) == "последние 50 сообщений"
    assert bot.format_period_text("unread", None) == "непрочитанные сообщения"
    assert "последние" in bot.format_period_text(None, None)


def test_similarity_and_connection_helpers():
    assert bot.calculate_similarity("abc", "abc") == 1.0
    assert bot._is_connection_error("Disconnected from server")
    assert bot._is_connection_error("Connection reset")
    assert not bot._is_connection_error("random error")


def test_handle_telegram_error_messages():
    err = bot._handle_telegram_error(Exception("connection reset"), "чтении")
    assert "Потеряно соединение" in str(err)
    err = bot._handle_telegram_error(Exception("bad request"), "чтении")
    assert "Ошибка при чтении" in str(err)


def test_init_telethon_client_uses_existing_authorized_session(monkeypatch):
    calls = []

    class FakeClient:
        def __init__(self, session_name, api_id, api_hash):
            calls.append(("init", session_name, api_id, api_hash))

        async def connect(self):
            calls.append("connect")

        async def is_user_authorized(self):
            calls.append("is_user_authorized")
            return True

        async def start(self, phone):
            calls.append(("start", phone))

    monkeypatch.setattr(bot, "TelegramClient", FakeClient)
    monkeypatch.setattr(bot.config, "SESSION_NAME", "session")
    monkeypatch.setattr(bot.config, "TELEGRAM_API_ID", 123)
    monkeypatch.setattr(bot.config, "TELEGRAM_API_HASH", "hash")
    monkeypatch.setattr(bot.config, "TELEGRAM_PHONE", "+10000000000")

    asyncio.run(bot.init_telethon_client())

    assert calls == [
        ("init", "session", 123, "hash"),
        "connect",
        "is_user_authorized",
    ]
    assert isinstance(bot.telethon_client, FakeClient)


def test_init_telethon_client_falls_back_to_start_when_unauthorized(monkeypatch):
    calls = []

    class FakeClient:
        def __init__(self, session_name, api_id, api_hash):
            calls.append(("init", session_name, api_id, api_hash))

        async def connect(self):
            calls.append("connect")

        async def is_user_authorized(self):
            calls.append("is_user_authorized")
            return False

        async def start(self, phone):
            calls.append(("start", phone))

    monkeypatch.setattr(bot, "TelegramClient", FakeClient)
    monkeypatch.setattr(bot.config, "SESSION_NAME", "session")
    monkeypatch.setattr(bot.config, "TELEGRAM_API_ID", 123)
    monkeypatch.setattr(bot.config, "TELEGRAM_API_HASH", "hash")
    monkeypatch.setattr(bot.config, "TELEGRAM_PHONE", "+10000000000")

    asyncio.run(bot.init_telethon_client())

    assert calls == [
        ("init", "session", 123, "hash"),
        "connect",
        "is_user_authorized",
        ("start", "+10000000000"),
    ]
    assert isinstance(bot.telethon_client, FakeClient)


def test_init_telethon_client_continues_when_auth_check_times_out(monkeypatch):
    calls = []

    class FakeClient:
        def __init__(self, session_name, api_id, api_hash):
            calls.append(("init", session_name, api_id, api_hash))

        async def connect(self):
            calls.append("connect")

        async def is_user_authorized(self):
            calls.append("is_user_authorized")
            await asyncio.sleep(0.05)
            return True

        async def start(self, phone):
            calls.append(("start", phone))

    monkeypatch.setattr(bot, "TelegramClient", FakeClient)
    monkeypatch.setattr(bot.config, "SESSION_NAME", "session")
    monkeypatch.setattr(bot.config, "TELEGRAM_API_ID", 123)
    monkeypatch.setattr(bot.config, "TELEGRAM_API_HASH", "hash")
    monkeypatch.setattr(bot.config, "TELEGRAM_PHONE", "+10000000000")
    monkeypatch.setattr(bot, "TELETHON_STARTUP_TIMEOUT_SECONDS", 0.01)

    asyncio.run(bot.init_telethon_client())

    assert calls == [
        ("init", "session", 123, "hash"),
        "connect",
        "is_user_authorized",
    ]
    assert isinstance(bot.telethon_client, FakeClient)


def test_find_best_match_variants():
    items = ["Project Alpha", "Finance", "Random"]
    get_title = lambda x: [x]  # noqa: E731

    exact_item, exact_name, exact_score = bot.find_best_match(
        "Finance", items, get_title, fuzzy=True
    )
    assert (exact_item, exact_name, exact_score) == ("Finance", "Finance", 1.0)

    sub_item, sub_name, sub_score = bot.find_best_match(
        "Proj", items, get_title, fuzzy=True
    )
    assert sub_item == "Project Alpha"
    assert sub_name == "Project Alpha"
    assert sub_score >= 0.9

    no_fuzzy_item, _, no_fuzzy_score = bot.find_best_match(
        "zzz", items, get_title, fuzzy=False
    )
    assert no_fuzzy_item is None
    assert no_fuzzy_score == 0.0


def test_utc_to_local_and_remove_emojis():
    naive = datetime(2026, 1, 1, 10, 0, 0)
    aware = datetime(2026, 1, 1, 10, 0, 0, tzinfo=timezone.utc)
    assert bot.utc_to_local(naive).tzinfo is not None
    assert bot.utc_to_local(aware).tzinfo is not None
    assert bot.remove_emojis("hi😀 test🚀") == "hi test"


def test_validate_command_payload_variants():
    payload = {
        "target_type": "chat",
        "target_name": "  Work  ",
        "period_type": "today",
        "period_value": 999,
        "mark_as_read": "yes",
        "query": "  summarize  ",
    }
    normalized = bot.validate_command_payload(payload)
    assert normalized["target_name"] == "Work"
    assert normalized["period_value"] is None
    assert normalized["mark_as_read"] is False
    assert normalized["query"] == "summarize"
    assert normalized["requested_model"] is None
    assert normalized["folder_mode"] is None

    combined = bot.validate_command_payload(
        payload | {"target_type": "folder", "folder_mode": "combined"}
    )
    assert combined["folder_mode"] == "combined"

    bad_target = payload | {"target_type": "invalid"}
    try:
        bot.validate_command_payload(bad_target)
        raise AssertionError("expected ValueError")
    except ValueError as e:
        assert "target_type" in str(e)

    bad_period = payload | {"period_type": "days", "period_value": "7"}
    try:
        bot.validate_command_payload(bad_period)
        raise AssertionError("expected ValueError")
    except ValueError as e:
        assert "period_value" in str(e)

    unread_payload = payload | {"period_type": "unread", "period_value": 123}
    normalized_unread = bot.validate_command_payload(unread_payload)
    assert normalized_unread["period_type"] == "unread"
    assert normalized_unread["period_value"] is None

    try:
        bot.validate_command_payload(payload | {"folder_mode": "merged"})
        raise AssertionError("expected ValueError")
    except ValueError as e:
        assert "folder_mode" in str(e)


def test_resolve_period_with_context_unread_and_fallback():
    context = {"period_type": "today", "period_value": None}

    period_type, period_value = bot.resolve_period_with_context(
        None,
        None,
        "суммаризируй все непрочитанные в папке AI",
        "суммаризируй все непрочитанные",
        context,
    )
    assert period_type == "unread"
    assert period_value is None

    period_type, period_value = bot.resolve_period_with_context(
        None,
        None,
        "суммаризируй папку AI",
        "суммаризируй",
        context,
    )
    assert period_type == "today"
    assert period_value is None

    period_type, period_value = bot.resolve_period_with_context(
        "days",
        7,
        "за неделю",
        "за неделю",
        context,
    )
    assert period_type == "days"
    assert period_value == 7


def test_validate_command_payload_schedule_variants():
    base = {
        "target_type": "chat",
        "target_name": "Work",
        "period_type": "today",
        "period_value": None,
        "mark_as_read": False,
        "query": "q",
    }
    payload = base | {
        "recurrence_type": "daily",
        "interval_days": None,
        "time": "20:00",
        "requested_model": "gpt-specific",
    }
    normalized = bot.validate_command_payload(payload)
    assert normalized["recurrence_type"] == "daily"
    assert normalized["time"] == "20:00"
    assert normalized["time_missing"] is False
    assert normalized["requested_model"] == "gpt-specific"

    interval_payload = payload | {
        "recurrence_type": "interval_days",
        "interval_days": 3,
    }
    normalized_interval = bot.validate_command_payload(interval_payload)
    assert normalized_interval["interval_days"] == 3

    no_schedule = bot.validate_command_payload(base)
    assert no_schedule["recurrence_type"] is None
    assert no_schedule["time"] is None
    assert no_schedule["time_missing"] is False

    missing_time = bot.validate_command_payload(payload | {"time": None})
    assert missing_time["recurrence_type"] == "daily"
    assert missing_time["time"] is None
    assert missing_time["time_missing"] is True

    try:
        bot.validate_command_payload(payload | {"time": "99:99"})
        raise AssertionError("expected ValueError")
    except ValueError as e:
        assert "Некорректное время" in str(e)


def test_split_markdown_chunks_keeps_escape_integrity():
    text = "abc\\_def\\*ghi"
    chunks = bot.split_markdown_chunks(text, 5)
    assert "".join(chunks) == text
    for chunk in chunks[:-1]:
        assert not chunk.endswith("\\")


def test_split_summary_chunks_keeps_numbered_news_items_intact():
    items = [
        f"{index}. Новость {index}\n- Источник {index}\n" + chr(96 + index) * 55
        for index in range(1, 4)
    ]
    text = "\n\n".join(items)

    chunks = bot._split_summary_chunks(text, max_length=100)

    assert chunks == items
    assert all(len(chunk) <= 100 for chunk in chunks)


def test_split_summary_chunks_uses_paragraphs_for_unnumbered_summary():
    paragraphs = ["Первая новость " + "a" * 60, "Вторая новость " + "b" * 60]

    chunks = bot._split_summary_chunks("\n\n".join(paragraphs), max_length=100)

    assert chunks == paragraphs


def test_split_summary_chunks_hard_splits_only_oversized_single_item():
    item = "1. Очень длинная новость\n" + "x" * 210

    chunks = bot._split_summary_chunks(item, max_length=100)

    assert "".join(chunks) == item
    assert all(len(chunk) <= 100 for chunk in chunks)


def test_render_markdownish_to_telegram_html_converts_common_patterns():
    src = "## Заголовок\n**жирный** и `код`\n[Ссылка](https://example.com)"
    out = bot._render_markdownish_to_telegram_html(src)
    assert "<b>Заголовок</b>" in out
    assert "<b>жирный</b>" in out
    assert "<code>код</code>" in out
    assert '<a href="https://example.com">Ссылка</a>' in out


def test_chatgpt_endpoint_is_fixed_and_contains_no_credentials():
    assert bot.OPENAI_RESPONSES_URL == "https://api.openai.com/v1/responses"
    assert "?" not in bot.OPENAI_RESPONSES_URL


def test_analyze_summary_quality_detects_artifacts_and_dates():
    history = "[2026-03-06 10:00:00] User: пример"
    bad_summary = (
        'Сводка: пункт,.attr(loading="lazy") и символы в录入 тексте. '
        "Дата: 14 марта 2026."
    )
    score, issues = bot._analyze_summary_quality(bad_summary, history)
    assert score > 0
    assert issues


def test_analyze_summary_quality_accepts_date_from_source_url():
    history = (
        "[2026-07-23 00:05:00] News: материал "
        "https://example.test/news/2026/07/22/story"
    )
    summary = "Главные события за 22 июля 2026 года."

    score, issues = bot._analyze_summary_quality(summary, history)

    assert score == 0
    assert issues == []


def test_analyze_summary_quality_accepts_literal_russian_dates_from_history():
    history = (
        "[2026-07-31 12:00:00] News: регистрация открыта до "
        "15 августа 2026, договор действует до 31 декабря 2032. "
        "Повтор: 15 августа 2026."
    )
    summary = "Сроки: 15 августа 2026 и 31 декабря 2032."

    score, issues = bot._analyze_summary_quality(summary, history)

    assert score == 0
    assert issues == []


@pytest.mark.parametrize(
    ("source", "summary"),
    [
        ("Книга заявок закрывается 09.11.2026.", "Закрытие — 9 ноября 2026 года."),
        ("Погашение 09.11.26.", "Погашение — 2026-11-09."),
        ("Погашение 9 ноября 2026.", "Погашение — 09.11.2026."),
        ("Расчёты 9 ноября.", "Расчёты — 09 НОЯБРЯ."),
        ("Расчёты 09.11.2026.", "Расчёты — 9 ноября."),
        ("Заявки 9–12 ноября 2026.", "С 09.11.2026 по 12 ноября 2026."),
        ("Заявки 9–12.11.2026.", "Открытие 9 ноября, закрытие 12 ноября 2026."),
        ("Заявки с 9 по 12 ноября 2026.", "Окно заявок 9–12.11.2026."),
        ("Заявки до 9-го ноября.", "Заявки до 9 ноября."),
        ("Встречи 9 и 23го декабря.", "Первая — 9 декабря, вторая — 23 декабря."),
        ("Встречи 9‑го и 23-го декабря 2026.", "Встречи 09.12.2026 и 23.12.2026."),
        ("Встречи 9 декабря и 23 декабря.", "Встречи 9 и 23го декабря."),
        ("Размещение 09.11.2026г.", "Размещение — 9 ноября 2026."),
        ("Отчёт 29 февраля 2028.", "Отчёт — 29 февраля."),
        ("Отчёт опубликован.", "Цена 96.52, купон 12.5%, версии 26.1.15 и v7.11.26."),
    ],
)
def test_summary_grounding_normalizes_equivalent_date_formats(source, summary):
    history = f"[2026-11-06 10:00:00] Invest: {source}"
    assert bot._analyze_summary_quality(summary, history) == (0, [])


@pytest.mark.parametrize(
    ("source", "summary"),
    [
        ("Расчёты 9 ноября.", "Расчёты — 9 ноября 2026."),
        ("Расчёты 09.11.2026.", "Расчёты — 09.11.27."),
        ("Расчёты 09.11.2026.", "Расчёты — 10 ноября."),
        ("Заявки 9–12 ноября.", "Заявки открываются 8–12 ноября."),
        ("Заявки 9–12 ноября.", "Размещение — 10 ноября."),
        ("Встречи 9 и 23го декабря.", "Встреча — 23 декабря 2026."),
        ("Встречи 9 и 23го декабря.", "Встречи 8 и 23 декабря."),
        ("Версия 4.2 и 23го декабря выйдет обновление.", "Обновление 2 декабря."),
        ("В посте опечатка: 31 ноября 2026.", "Расчёты — 31 ноября 2026."),
    ],
)
def test_summary_grounding_rejects_unconfirmed_dates(source, summary):
    history = f"[2026-11-06 10:00:00] Invest: {source}"
    score, issues = bot._analyze_summary_quality(summary, history)
    assert score == 1
    assert len(issues) == 1 and issues[0].startswith(bot.UNSUPPORTED_SUMMARY_DATES)


def test_combined_source_absence_claim_detection_is_high_precision():
    assert bot._claims_combined_sources_missing(
        "В предоставленной истории содержится информация только от одного "
        "канала. Сообщения из других источников отсутствуют."
    )
    assert bot._claims_combined_sources_missing(
        "Сообщения от остальных каналов в данных не представлены."
    )
    assert not bot._claims_combined_sources_missing(
        "Эту конкретную новость сообщил только один канал; остальные события "
        "подтверждены несколькими источниками."
    )


def test_analyze_summary_quality_detects_boilerplate():
    history = "[2026-03-10 13:08:44] User: пример"
    bad_summary = (
        "## Суммаризация сообщения\n\n"
        "Статус выполнения запроса:\n"
        "- Отмечено как прочитанное: да\n"
    )
    score, issues = bot._analyze_summary_quality(bad_summary, history)
    assert score > 0
    assert any("служебные шаблоны" in issue for issue in issues)


def test_analyze_summary_quality_allows_common_tech_mixed_tokens():
    history = "[2026-03-10 13:08:44] User: обсуждали AI-кодинг и LangFuse"
    summary = (
        "Обсуждали AI-кодинга, LLM-инструменты и доработки LangFuse-ом "
        "для проверки агентного флоу."
    )
    score, issues = bot._analyze_summary_quality(summary, history)
    assert score == 0
    assert issues == []


def test_cleanup_summary_text_removes_attr_artifacts_and_boilerplate():
    src = (
        '## Суммаризация сообщения\n\n'
        '**Тема:** Как AI-кодинг-агенты формируют стек.\n'
        'Текст,.attr(loading="lazy")\n\n'
        '---\n'
        'Статус выполнения запроса:\n'
        '- Отмечено как прочитанное: да\n\n'
        'Примечание: требуется техническая реализация.\n'
    )
    cleaned = bot._cleanup_summary_text(src)
    assert "Суммаризация сообщения" not in cleaned
    assert "Тема:" not in cleaned
    assert ".attr(" not in cleaned
    assert "Статус выполнения запроса" not in cleaned
    assert "Примечание" not in cleaned
    assert "\n\n\n" not in cleaned


def test_format_llm_stats_shows_rejected_separately():
    text = bot._format_llm_stats(
        {
            "model/test": {
                "requests": 3,
                "rate_limits": 1,
                "successes": 1,
                "rejected": 1,
                "errors": 1,
            }
        }
    )
    assert "LLM-статистика:" in text
    assert "принято 1" in text
    assert "отклонено 1" in text
    assert "тех. ошибок 1" in text


def test_merge_llm_stats_accumulates_across_chats():
    merged = bot._merge_llm_stats(
        {"model/a": {"requests": 1, "rate_limits": 0, "successes": 1, "rejected": 0, "errors": 0}},
        {
            "model/a": {"requests": 2, "rate_limits": 1, "successes": 0, "rejected": 1, "errors": 0},
            "model/b": {"requests": 1, "rate_limits": 0, "successes": 1, "rejected": 0, "errors": 0},
        },
    )
    assert merged["model/a"] == {
        "requests": 3,
        "rate_limits": 1,
        "successes": 1,
        "rejected": 1,
        "errors": 0,
    }
    assert merged["model/b"]["requests"] == 1


def test_format_operation_summary_includes_aggregate_stats():
    text = bot._format_operation_summary(
        total_chats=2,
        processed_count=2,
        skipped_count=1,
        mark_as_read=True,
        llm_stats={
            "model/test": {
                "requests": 3,
                "rate_limits": 1,
                "successes": 1,
                "rejected": 1,
                "errors": 1,
            }
        },
    )
    assert "Обработано чатов: 2 (пропущено: 1)" in text
    assert "Сообщения отмечены как прочитанные" in text
    assert "LLM-статистика:" in text


def test_build_analysis_query_strips_schedule_and_mark_as_read():
    query = (
        "суммаризируй все непрочитанные чаты в папке AI, "
        "отметь их как прочитанные и присылай мне саммари каждый день в 10:00"
    )
    cleaned = bot._build_analysis_query(query)
    assert "отметь их как прочитанные" not in cleaned.lower()
    assert "каждый день" not in cleaned.lower()
    assert "10:00" not in cleaned
    assert "суммаризируй все непрочитанные чаты в папке AI" in cleaned

    morning_cleaned = bot._build_analysis_query(
        "каждое утро в 10:00 сделай сводку топ-10 новостей по каналам из папки news"
    )
    assert "каждое утро" not in morning_cleaned.lower()
    assert "10:00" not in morning_cleaned
    assert "топ-10 новостей" in morning_cleaned

    search_cleaned = bot._build_analysis_query(
        "в папке news найди все упоминания WB и отметь их как прочитанные"
    )
    assert "найди все упоминания WB" in search_cleaned
    assert "отметь их как прочитанные" not in search_cleaned.lower()


def test_build_analysis_query_strips_requested_model_clause():
    query = "суммаризируй папку AI с помощью gpt-specific"
    cleaned = bot._build_analysis_query(query)
    assert "gpt-specific" not in cleaned
    assert "с помощью" not in cleaned.lower()
    assert cleaned == "суммаризируй папку AI"

    model_cleaned = bot._build_analysis_query(
        "сделай общую сводку папки news за сегодня через gpt-specific"
    )
    assert model_cleaned == "сделай общую сводку папки news за сегодня"


def test_resolve_requested_model_override_uses_exact_parser_slug():
    assert bot._resolve_requested_model_override("любой текст", None) is None
    assert (
        bot._resolve_requested_model_override(
            "Сделай сводку папки news", "gpt-specific"
        )
        == "gpt-specific"
    )


def test_compact_query_for_display():
    assert bot._compact_query_for_display(None) == "(пусто)"
    assert bot._compact_query_for_display("  a   b   c  ", max_length=20) == "a b c"
    assert bot._compact_query_for_display("x" * 30, max_length=10) == "xxxxxxx..."


def test_looks_like_schedule_request_variants():
    assert bot._looks_like_schedule_request("суммаризируй каждый день в 20:00")
    assert bot._looks_like_schedule_request("делай сводку каждое утро в 10:00")
    assert bot._looks_like_schedule_request("присылай дайджест по утрам в 09:00")
    assert bot._looks_like_schedule_request("раз в 3 дня в 19:30")
    assert bot._looks_like_schedule_request("weekly summary at 10:00")
    assert not bot._looks_like_schedule_request("суммаризируй чат работа")


def test_apply_schedule_intent_guard_ignores_hallucinated_schedule():
    recurrence_type, interval_days, schedule_time, schedule_time_missing = (
        bot._apply_schedule_intent_guard(
            schedule_intent=False,
            recurrence_type="daily",
            interval_days=None,
            schedule_time="10:00",
            schedule_time_missing=False,
            user_message="суммаризируй папку AI за вчера",
        )
    )
    assert recurrence_type is None
    assert interval_days is None
    assert schedule_time is None
    assert schedule_time_missing is False


def test_apply_schedule_intent_guard_keeps_explicit_schedule():
    recurrence_type, interval_days, schedule_time, schedule_time_missing = (
        bot._apply_schedule_intent_guard(
            schedule_intent=True,
            recurrence_type="interval_days",
            interval_days=3,
            schedule_time="19:30",
            schedule_time_missing=False,
            user_message="суммаризируй папку AI раз в 3 дня в 19:30",
        )
    )
    assert recurrence_type == "interval_days"
    assert interval_days == 3
    assert schedule_time == "19:30"
    assert schedule_time_missing is False


def test_apply_parser_intent_guards_fixes_hallucinated_unread_and_mark():
    target_type, period_type, period_value, mark_as_read = (
        bot._apply_parser_intent_guards(
            user_message="суммаризируй все чаты в папке AI за вчера",
            target_type="chat",
            period_type="unread",
            period_value=None,
            mark_as_read=True,
        )
    )

    assert target_type == "folder"
    assert period_type == "yesterday"
    assert period_value is None
    assert mark_as_read is False


def test_apply_parser_intent_guards_keeps_explicit_unread_and_mark():
    target_type, period_type, period_value, mark_as_read = (
        bot._apply_parser_intent_guards(
            user_message=(
                "суммаризируй непрочитанные сообщения в папке AI и отметь как прочитанные"
            ),
            target_type="folder",
            period_type="unread",
            period_value=None,
            mark_as_read=True,
        )
    )

    assert target_type == "folder"
    assert period_type == "unread"
    assert period_value is None
    assert mark_as_read is True


def test_has_mark_as_read_intent_with_intermediate_words():
    assert bot._has_mark_as_read_intent("отметь их как прочитанные")
    assert bot._has_mark_as_read_intent("пометь сообщения прочитанными")
    assert bot._has_mark_as_read_intent("mark them as read")
    assert not bot._has_mark_as_read_intent("суммаризируй чат")


def test_apply_parser_intent_guards_corrects_explicit_yesterday_from_today():
    target_type, period_type, period_value, mark_as_read = (
        bot._apply_parser_intent_guards(
            user_message="суммаризируй все чаты в папке AI за вчера",
            target_type="folder",
            period_type="today",
            period_value=None,
            mark_as_read=False,
        )
    )

    assert target_type == "folder"
    assert period_type == "yesterday"
    assert period_value is None
    assert mark_as_read is False


def test_resolve_folder_mode_for_cross_folder_queries():
    assert (
        bot.resolve_folder_mode(
            user_message="суммаризируй папку AI",
            target_type="folder",
            parsed_folder_mode=None,
        )
        == "per_chat"
    )
    assert (
        bot.resolve_folder_mode(
            user_message="в папке news за вчера найти все упоминания складов WB",
            target_type="folder",
            parsed_folder_mode=None,
        )
        == "combined"
    )
    assert (
        bot.resolve_folder_mode(
            user_message="сделай топ-10 новостей по всем непрочитанным каналам в папке news",
            target_type="folder",
            parsed_folder_mode=None,
        )
        == "combined"
    )
    assert (
        bot.resolve_folder_mode(
            user_message="сделай отдельное саммари по каждому каналу отдельно",
            target_type="folder",
            parsed_folder_mode="combined",
        )
        == "per_chat"
    )
    assert (
        bot.resolve_folder_mode(
            user_message="суммаризируй чат Work",
            target_type="chat",
            parsed_folder_mode="combined",
        )
        is None
    )


def test_init_scheduler_recomputes_stale_next_run(monkeypatch):
    now = datetime.now().astimezone()
    stale = (now - timedelta(days=1)).isoformat()
    records = [
        {
            "id": "sch1",
            "next_run": stale,
            "last_run": None,
            "recurrence_type": "daily",
            "time": now.strftime("%H:%M"),
            "interval_days": None,
            "weekday": None,
            "day_of_month": None,
        }
    ]
    scheduled = []

    class DummyScheduler:
        def __init__(self, timezone=None):
            self.timezone = timezone
            self.started = False

        def start(self):
            self.started = True

        def shutdown(self, wait=False):
            return None

    async def fake_load_and_refresh(now_local):
        refreshed = [item.copy() for item in records]
        refreshed[0]["next_run"] = (now_local + timedelta(days=1)).isoformat()
        return refreshed

    monkeypatch.setattr(bot, "scheduler", None)
    monkeypatch.setattr(bot, "AsyncIOScheduler", DummyScheduler)
    monkeypatch.setattr(
        bot, "_load_and_refresh_schedule_records", fake_load_and_refresh
    )
    monkeypatch.setattr(
        bot, "_schedule_next_job", lambda rec: scheduled.append(rec.copy())
    )

    asyncio.run(bot.init_scheduler(object()))

    assert scheduled
    rewritten = scheduled[0]["next_run"]
    assert bot._parse_iso_datetime(rewritten) > now

    asyncio.run(bot.shutdown_scheduler())


def test_load_and_refresh_schedule_records_skips_invalid(tmp_path, monkeypatch):
    now = datetime.now().astimezone()
    schedules_file = tmp_path / "schedules.db"
    save_schedules(
        schedules_file,
        [
            {
                "id": "ok1",
                "chat_id": 10,
                "target_type": "chat",
                "target_name": "Work",
                "period_type": "today",
                "period_value": None,
                "query": "q",
                "mark_as_read": False,
                "recurrence_type": "daily",
                "time": "20:00",
                "next_run": "",
                "last_run": None,
                "created_at": now.isoformat(),
                "interval_days": None,
                "weekday": None,
                "day_of_month": None,
            },
            {
                "id": "bad1",
                "chat_id": 10,
                "target_type": "chat",
                "target_name": "Work",
                "period_type": None,
                "period_value": None,
                "query": "q",
                "mark_as_read": False,
                "recurrence_type": "daily",
                "time": "99:99",
                "next_run": "",
                "last_run": None,
                "created_at": now.isoformat(),
                "interval_days": None,
                "weekday": None,
                "day_of_month": None,
            },
        ],
    )
    monkeypatch.setattr(bot, "SCHEDULES_FILE", schedules_file)

    records = asyncio.run(bot._load_and_refresh_schedule_records(now))
    assert len(records) == 1
    assert records[0]["id"] == "ok1"


def test_dialog_filter_helpers(monkeypatch):
    class FakeUser:
        def __init__(self, user_id, bot_user=False, contact=False):
            self.id = user_id
            self.bot = bot_user
            self.contact = contact

    class FakeChat:
        def __init__(self, chat_id):
            self.id = chat_id

    class FakeChannel:
        def __init__(self, channel_id, megagroup=False):
            self.id = channel_id
            self.megagroup = megagroup

    import telegram_folders
    monkeypatch.setattr(telegram_folders, "User", FakeUser)
    monkeypatch.setattr(telegram_folders, "Chat", FakeChat)
    monkeypatch.setattr(telegram_folders, "Channel", FakeChannel)

    group_dialog = SimpleNamespace(
        entity=FakeChat(10),
        unread_count=5,
        folder_id=0,
        notify_settings=None,
        dialog=None,
    )
    group_filter = SimpleNamespace(
        include_peers=[],
        exclude_peers=[],
        pinned_peers=[],
        bots=False,
        contacts=False,
        non_contacts=False,
        groups=True,
        broadcasts=False,
        exclude_read=False,
        exclude_muted=False,
        exclude_archived=False,
    )
    assert bot._dialog_in_filter(group_dialog, group_filter) is True

    group_filter.exclude_read = True
    group_dialog.unread_count = 0
    assert bot._dialog_in_filter(group_dialog, group_filter) is False

    include_only_filter = SimpleNamespace(
        include_peers=[SimpleNamespace(chat_id=10)],
        exclude_peers=[],
        pinned_peers=[],
        bots=False,
        contacts=False,
        non_contacts=False,
        groups=False,
        broadcasts=False,
        exclude_read=False,
        exclude_muted=False,
        exclude_archived=False,
    )
    group_dialog.unread_count = 0
    assert bot._dialog_in_filter(group_dialog, include_only_filter) is True
    include_only_filter.exclude_muted = True
    group_dialog.notify_settings = SimpleNamespace(
        mute_until=int(datetime.now(timezone.utc).timestamp()) + 3600
    )
    assert bot._dialog_in_filter(group_dialog, include_only_filter) is True
    include_only_filter.exclude_muted = False
    include_only_filter.exclude_archived = True
    group_dialog.notify_settings = None
    group_dialog.folder_id = 1
    assert bot._dialog_in_filter(group_dialog, include_only_filter) is True

    user_dialog = SimpleNamespace(
        entity=FakeUser(42, bot_user=True, contact=False),
        unread_count=1,
        folder_id=0,
        notify_settings=None,
        dialog=None,
    )
    bot_filter = SimpleNamespace(
        include_peers=[],
        exclude_peers=[],
        pinned_peers=[],
        bots=True,
        contacts=False,
        non_contacts=False,
        groups=False,
        broadcasts=False,
        exclude_read=False,
        exclude_muted=False,
        exclude_archived=False,
    )
    assert bot._dialog_in_filter(user_dialog, bot_filter) is True


def test_get_chats_in_folder_collects_matching_dialogs(monkeypatch):
    folder_filter = SimpleNamespace(
        id=23,
        title="AI",
        include_peers=[],
        exclude_peers=[],
        pinned_peers=[],
        bots=False,
        contacts=False,
        non_contacts=False,
        groups=True,
        broadcasts=False,
        exclude_read=False,
        exclude_muted=False,
        exclude_archived=False,
    )

    dialogs = [
        SimpleNamespace(
            entity=SimpleNamespace(id=101, title="Match 1"),
            unread_count=3,
            dialog=SimpleNamespace(read_inbox_max_id=55),
        ),
        SimpleNamespace(
            entity=SimpleNamespace(id=102, title="Skip"),
            unread_count=0,
            dialog=SimpleNamespace(read_inbox_max_id=77),
        ),
        SimpleNamespace(
            entity=SimpleNamespace(id=103, title="Match 2"),
            unread_count=1,
            dialog=SimpleNamespace(read_inbox_max_id=None),
        ),
    ]

    async def fake_iter_dialogs():
        for dialog in dialogs:
            yield dialog

    async def fake_get_dialogs(limit=1):
        return [dialogs[0]][:limit]

    monkeypatch.setattr(bot, "ensure_telethon_connected", lambda: asyncio.sleep(0))
    monkeypatch.setattr(
        bot, "_compile_dialog_filter", lambda dialog_filter: {"compiled": True}
    )
    monkeypatch.setattr(
        bot,
        "_dialog_in_filter",
        lambda dialog, dialog_filter, compiled_filter=None: dialog.entity.id != 102,
    )
    monkeypatch.setattr(
        bot,
        "get_chat_display_name",
        lambda entity: getattr(entity, "title", str(entity.id)),
    )
    monkeypatch.setattr(
        bot,
        "telethon_client",
        SimpleNamespace(
            iter_dialogs=fake_iter_dialogs,
            get_dialogs=fake_get_dialogs,
        ),
    )

    chats = asyncio.run(bot.get_chats_in_folder(folder_filter))

    assert chats == [
        (dialogs[0].entity, "Match 1", 3, 55),
        (dialogs[2].entity, "Match 2", 1, None),
    ]


def test_get_chats_in_folder_times_out_before_first_dialog(monkeypatch):
    folder_filter = SimpleNamespace(
        id=23,
        title="AI",
        include_peers=[],
        exclude_peers=[],
        pinned_peers=[],
        bots=False,
        contacts=False,
        non_contacts=False,
        groups=True,
        broadcasts=False,
        exclude_read=False,
        exclude_muted=False,
        exclude_archived=False,
    )

    async def fake_iter_dialogs():
        await asyncio.sleep(0.05)
        yield SimpleNamespace(entity=SimpleNamespace(id=1, title="Late"))

    async def fake_get_dialogs(limit=1):
        return []

    monkeypatch.setattr(bot, "ensure_telethon_connected", lambda: asyncio.sleep(0))
    monkeypatch.setattr(
        bot, "_compile_dialog_filter", lambda dialog_filter: {"compiled": True}
    )
    monkeypatch.setattr(bot, "ITER_DIALOGS_FIRST_DIALOG_TIMEOUT_SECONDS", 0.01)
    monkeypatch.setattr(
        bot,
        "telethon_client",
        SimpleNamespace(
            iter_dialogs=fake_iter_dialogs,
            get_dialogs=fake_get_dialogs,
        ),
    )

    try:
        asyncio.run(bot.get_chats_in_folder(folder_filter))
        raise AssertionError("expected Exception")
    except Exception as e:
        assert "Ошибка при получении чатов из папки" in str(e)
        assert "Telegram слишком долго не отдает список диалогов" in str(e)


def test_get_chats_in_folder_wraps_iter_dialogs_errors(monkeypatch):
    folder_filter = SimpleNamespace(
        id=23,
        title="AI",
        include_peers=[],
        exclude_peers=[],
        pinned_peers=[],
        bots=False,
        contacts=False,
        non_contacts=False,
        groups=True,
        broadcasts=False,
        exclude_read=False,
        exclude_muted=False,
        exclude_archived=False,
    )

    async def fake_iter_dialogs():
        raise RuntimeError("iter stalled")
        yield  # pragma: no cover

    async def fake_get_dialogs(limit=1):
        return []

    monkeypatch.setattr(bot, "ensure_telethon_connected", lambda: asyncio.sleep(0))
    monkeypatch.setattr(
        bot, "_compile_dialog_filter", lambda dialog_filter: {"compiled": True}
    )
    monkeypatch.setattr(
        bot,
        "telethon_client",
        SimpleNamespace(
            iter_dialogs=fake_iter_dialogs,
            get_dialogs=fake_get_dialogs,
        ),
    )

    try:
        asyncio.run(bot.get_chats_in_folder(folder_filter))
        raise AssertionError("expected Exception")
    except Exception as e:
        assert "Ошибка при получении чатов из папки" in str(e)
        assert "iter stalled" in str(e)


def test_probe_dialog_listing_success(monkeypatch):
    dialog = SimpleNamespace(entity=SimpleNamespace(id=11, title="Probe chat"))

    async def fake_get_dialogs(limit=1):
        return [dialog]

    monkeypatch.setattr(
        bot, "telethon_client", SimpleNamespace(get_dialogs=fake_get_dialogs)
    )

    asyncio.run(bot._probe_dialog_listing("folder 'AI'"))


def test_probe_dialog_listing_times_out(monkeypatch):
    async def fake_get_dialogs(limit=1):
        await asyncio.sleep(0.05)
        return []

    monkeypatch.setattr(
        bot, "telethon_client", SimpleNamespace(get_dialogs=fake_get_dialogs)
    )
    monkeypatch.setattr(bot, "DIALOGS_PROBE_TIMEOUT_SECONDS", 0.01)

    try:
        asyncio.run(bot._probe_dialog_listing("folder 'AI'"))
        raise AssertionError("expected Exception")
    except Exception as e:
        assert "get_dialogs(limit=1)" in str(e)


def test_get_folders_supports_legacy_and_wrapped_results(monkeypatch):
    filters = [
        SimpleNamespace(id=23, title="AI"),
        SimpleNamespace(id=24, title="Work"),
        SimpleNamespace(id=None, title="Ignored"),
    ]

    async def fake_ensure_connected():
        return None

    class FakeClientLegacy:
        async def __call__(self, request):
            return filters

    class FakeClientWrapped:
        async def __call__(self, request):
            return SimpleNamespace(filters=filters)

    monkeypatch.setattr(bot, "ensure_telethon_connected", fake_ensure_connected)

    monkeypatch.setattr(bot, "telethon_client", FakeClientLegacy())
    folders_legacy = asyncio.run(bot.get_folders())
    assert folders_legacy == {23: filters[0], 24: filters[1]}

    monkeypatch.setattr(bot, "telethon_client", FakeClientWrapped())
    folders_wrapped = asyncio.run(bot.get_folders())
    assert folders_wrapped == {23: filters[0], 24: filters[1]}


def test_get_folders_returns_empty_dict_on_timeout(monkeypatch):
    async def fake_ensure_connected():
        return None

    class FakeClient:
        async def __call__(self, request):
            await asyncio.sleep(0.05)
            return []

    monkeypatch.setattr(bot, "ensure_telethon_connected", fake_ensure_connected)
    monkeypatch.setattr(bot, "telethon_client", FakeClient())
    monkeypatch.setattr(bot, "GET_FOLDERS_TIMEOUT_SECONDS", 0.01)

    folders = asyncio.run(bot.get_folders())

    assert folders == {}


def test_get_dialog_filter_title_supports_text_with_entities():
    assert bot.get_dialog_filter_title(SimpleNamespace(title="AI")) == "AI"
    assert (
        bot.get_dialog_filter_title(
            SimpleNamespace(title=SimpleNamespace(text="AI folder"))
        )
        == "AI folder"
    )


def test_is_dialog_muted_variants():
    future_ts = int(datetime.now(timezone.utc).timestamp()) + 3600
    past_ts = int(datetime.now(timezone.utc).timestamp()) - 3600
    muted_dialog = SimpleNamespace(
        notify_settings=SimpleNamespace(mute_until=future_ts), dialog=None
    )
    unmuted_dialog = SimpleNamespace(
        notify_settings=SimpleNamespace(mute_until=past_ts), dialog=None
    )
    assert bot._is_dialog_muted(muted_dialog) is True
    assert bot._is_dialog_muted(unmuted_dialog) is False


def test_generate_channel_link():
    public_entity = SimpleNamespace(username="chan", id=-1001234567890, title="Channel")
    assert (
        bot.generate_channel_link(public_entity, message_id=15)
        == "https://t.me/chan/15"
    )
    assert bot.generate_channel_link(public_entity) == "https://t.me/chan"

    private_entity = SimpleNamespace(id=-1001234567890, title="Private")
    assert (
        bot.generate_channel_link(private_entity, message_id=42)
        == "https://t.me/c/1234567890/42"
    )
    assert bot.generate_channel_link(private_entity, message_id=0) is None

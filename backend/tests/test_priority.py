from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from app.priority import Priority, PrioritySource, assess, infer_deadline, rules, score_to_priority

NOW = datetime(2026, 11, 23, 10, tzinfo=ZoneInfo("Europe/Moscow"))


@pytest.mark.parametrize(
    ("title", "points", "rule"),
    [
        ("Срочная закупка", 40, "urgent"),
        ("Ответить asap", 40, "urgent"),
        ("Передать прямо сейчас", 40, "urgent"),
        ("Аврал на сервере", 40, "urgent"),
        ("Подготовить материалы на этой неделе", 16, "soon"),
        ("Разобрать позже, когда-нибудь", -20, "deferred"),
        ("Не очень срочно", -16, "negated_urgency"),
        ("Не горит", -20, "negated_urgency"),
        ("Проверить срочность", 0, None),
        ("Купить хлеб", -6, "short_household"),
        ("Подготовка к экзамену", 18, "importance_education"),
        ("Оплата счёта и долга", 18, "importance_finance"),
        ("Записаться к врачу", 18, "importance_health"),
        ("Проверка отчёта", 18, "importance_work"),
        ("Подготовиться к собеседованию", 18, "importance_work"),
        ("Уточнить статус дедлайна", 18, "importance_deadline"),
    ],
)
def test_text_signals(title: str, points: int, rule: str | None) -> None:
    result = assess(title, None, now=NOW)
    assert result.score == points
    if rule is not None:
        assert rule in [signal.rule for signal in result.signals]


def test_positive_urgency_counts_once_and_negations_are_local() -> None:
    result = assess("Не срочно. Однако сегодня, прямо сейчас, завтра", None, now=NOW)
    assert result.score == 20
    assert [(signal.rule, signal.points) for signal in result.signals] == [
        ("urgent", 40), ("negated_urgency", -20),
    ]


def test_importance_is_capped_and_negated_category_is_ignored() -> None:
    result = assess("Экзамен, отчёт, оплата. Не дедлайн", None, now=NOW)
    assert result.score == 36
    assert sorted(signal.points for signal in result.signals) == [0, 18, 18]


def test_style_bonuses_are_bounded() -> None:
    result = assess("ОЧЕНЬ ОЧЕНЬ!!! Проверить!!!", None, now=NOW)
    assert result.score == 10
    assert {signal.rule for signal in result.signals} == {"exclamations", "caps", "repetition"}


def test_repeated_word_adds_bonus() -> None:
    assert assess("Проверить проверить детали", None, now=NOW).score == 4


@pytest.mark.parametrize(
    ("message", "day", "hour", "minute"),
    [
        ("Нужно до пятницы", 27, 23, 59),
        ("Сдать через 3 дня", 26, 23, 59),
        ("Встреча завтра до 18:00", 24, 18, 0),
        ("Начать послезавтра в 9:05", 25, 9, 5),
        ("Сегодня до 11:00", 23, 11, 0),
        ("Крайний срок 2026-11-30", 30, 23, 59),
        ("Завтра, итог к 2026-11-30T16:40:00", 30, 16, 40),
    ],
)
def test_deadline_parsing(message: str, day: int, hour: int, minute: int) -> None:
    deadline = infer_deadline("Прочитать", message, reference=NOW)
    assert deadline is not None
    assert (deadline.day, deadline.hour, deadline.minute) == (day, hour, minute)
    assert deadline.tzinfo == NOW.tzinfo


def test_iso_utc_and_earliest_candidate() -> None:
    deadline = infer_deadline(
        "К 2026-11-24T12:00+03:00 или к 2026-11-24T08:00Z", None, reference=NOW,
    )
    assert deadline == datetime(2026, 11, 24, 8, tzinfo=UTC)


def test_invalid_and_negated_dates_are_ignored() -> None:
    deadline = infer_deadline("Не завтра. 2026-02-30. Сегодня до 25:00", None, reference=NOW)
    assert deadline is None


def test_current_weekday_and_next_week_wrap() -> None:
    deadline = infer_deadline("До понедельника", None, reference=NOW)
    assert deadline is not None and deadline.date() == NOW.date()
    friday = NOW + timedelta(days=4)
    deadline = infer_deadline("До понедельника", None, reference=friday)
    assert deadline is not None and deadline.date() == (NOW + timedelta(days=7)).date()


@pytest.mark.parametrize(
    ("delta", "points", "rule"),
    [
        (timedelta(minutes=-1), 80, "deadline_overdue"),
        (timedelta(hours=1), 30, "deadline_today"),
        (timedelta(days=1), 22, "deadline_within_three_days"),
        (timedelta(days=3), 22, "deadline_within_three_days"),
        (timedelta(days=4), 12, "deadline_within_week"),
        (timedelta(days=7), 12, "deadline_within_week"),
        (timedelta(days=8), 4, "deadline_later"),
    ],
)
def test_deadline_bands(delta: timedelta, points: int, rule: str) -> None:
    deadline = (NOW + delta).astimezone(UTC)
    result = assess("Проверить", None, now=NOW, deadline=deadline)
    assert result.score == points
    assert result.signals[0].rule == rule


def test_near_midnight_uses_calendar_days_in_configured_timezone() -> None:
    now = NOW.replace(hour=23, minute=55)
    result = assess("Закончить", None, now=now, deadline=(now + timedelta(minutes=10)).astimezone(UTC))
    assert result.score == 22


@pytest.mark.parametrize(
    ("score", "priority"),
    [
        (-20, Priority.LOW), (19, Priority.LOW), (20, Priority.MEDIUM),
        (54, Priority.MEDIUM), (55, Priority.HIGH), (84, Priority.HIGH), (85, Priority.CRITICAL),
    ],
)
def test_priority_boundaries(score: int, priority: Priority) -> None:
    assert score_to_priority(score) == priority


def test_manual_priority_overrides_score_but_keeps_explanation() -> None:
    result = assess(
        "СРОЧНО оплатить долг", None, now=NOW, deadline=NOW - timedelta(days=1),
        manual_priority=Priority.LOW,
    )
    assert result.priority == Priority.LOW
    assert result.source == PrioritySource.MANUAL
    assert result.score >= 85
    assert sum(signal.points for signal in result.signals) == result.score


def test_rules_report_the_scoring_parameters() -> None:
    settings = rules()
    assert settings["thresholds"] == {"critical": 85, "high": 55, "medium": 20, "low": None}
    assert settings["deadline"]["overdue"] == 80

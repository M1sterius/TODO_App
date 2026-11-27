"""Deterministic task scoring with no dependencies outside the standard library."""

from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from enum import StrEnum
import re
from typing import Literal


class Priority(StrEnum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class PrioritySource(StrEnum):
    AUTO = "auto"
    MANUAL = "manual"


@dataclass(frozen=True)
class Signal:
    rule: str
    points: int
    detail: str


@dataclass(frozen=True)
class Assessment:
    priority: Priority
    source: PrioritySource
    score: int
    signals: list[Signal]


URGENCY: dict[str, tuple[int, tuple[str, ...]]] = {
    "urgent": (
        40,
        (
            "срочно", "срочный", "срочная", "срочное", "срочные", "срочного",
            "срочную", "срочной", "срочным", "срочных", "немедленно", "asap",
            "горит", "аврал", "аврала", "аврале", "критично", "критичный",
            "критичная", "критичное", "критические", "сегодня", "прямо сейчас",
        ),
    ),
    "soon": (16, ("завтра", "на неделе", "на этой неделе")),
    "deferred": (-20, ("когда-нибудь", "потом", "не к спеху")),
}

IMPORTANCE: dict[str, tuple[str, ...]] = {
    "education": (
        "экзамен", "экзамена", "экзамену", "экзаменом", "экзамене", "экзамены",
        "экзаменов", "зачет", "зачета", "зачету", "зачетом", "зачете", "зачеты",
    ),
    "finance": (
        "оплата", "оплаты", "оплату", "оплате", "оплатой", "оплатить", "оплачу",
        "счет", "счета", "счету", "счетом", "счете", "счетов", "долг", "долга",
        "долги", "долгу", "долгов", "задолженность",
    ),
    "health": (
        "здоровье", "здоровья", "здоровьем", "врач", "врача", "врачу", "врачом",
        "враче", "врачи", "врачей",
    ),
    "work": (
        "работа", "работы", "работу", "работе", "работой", "собеседование",
        "собеседования", "собеседовании", "собеседованию", "собеседованием",
        "собеседований", "отчет", "отчета", "отчету",
        "отчетом", "отчете", "отчеты", "отчетов",
    ),
    "deadline": (
        "дедлайн", "дедлайна", "дедлайну", "дедлайном", "дедлайне",
        "дедлайны", "дедлайнов",
    ),
}
IMPORTANCE_WEIGHT = 18
IMPORTANCE_LIMIT = 2
NEGATION_WEIGHT = -20
STYLE_WEIGHTS = {"exclamations": 3, "caps": 3, "repetition": 4}
HOUSEHOLD_WEIGHT = -6
HOUSEHOLD_ACTIONS = (
    "купить", "заказать", "убрать", "убраться", "помыть", "постирать",
    "выбросить", "вынести", "забрать", "полить",
)
HOUSEHOLD_NOUNS = (
    "хлеб", "молоко", "мусор", "посуду", "белье", "цветы", "комнату", "продукты",
)
DEADLINE_WEIGHTS = {
    "overdue": 80, "today": 30, "within_three_days": 22, "within_week": 12, "later": 4,
}
THRESHOLDS = {Priority.CRITICAL: 85, Priority.HIGH: 55, Priority.MEDIUM: 20}


def phrase_pattern(words: tuple[str, ...]) -> re.Pattern[str]:
    phrases = "|".join(re.escape(word) for word in sorted(words, key=len, reverse=True))
    return re.compile(r"(?<![\w-])(?:" + phrases + r")(?![\w-])")


WORD_RULES = {
    **{key: phrase_pattern(words) for key, (_, words) in URGENCY.items()},
    **{key: phrase_pattern(words) for key, words in IMPORTANCE.items()},
}
TOKEN = re.compile(r"[^\W\d_]+(?:-[^\W\d_]+)*")
NEGATION = re.compile(r"\b(?:не|ни)\s+(?:(?:так|очень|особо|слишком|совсем|обязательно|такое|уже)\s+){0,2}$")
WEEKDAYS = {
    "понедельника": 0,
    "вторника": 1,
    "среды": 2,
    "четверга": 3,
    "пятницы": 4,
    "субботы": 5,
    "воскресенья": 6,
}
ISO = re.compile(
    r"(?<!\w)(?P<date>[0-9]{4}-[0-9]{2}-[0-9]{2})"
    r"(?:(?:[tT]|\s+)(?P<time>[0-9]{2}:[0-9]{2}(?::[0-9]{2}(?:\.[0-9]{1,6})?)?)"
    r"(?P<zone>[zZ]|[+-][0-9]{2}:?[0-9]{2})?)?(?!\w)"
)
RELATIVE = re.compile(
    r"(?<![\w-])(?P<phrase>сегодня|завтра|послезавтра|"
    r"через\s+(?P<days>[0-9]{1,4})\s+(?:день|дня|дней)|"
    r"до\s+(?P<weekday>" + "|".join(WEEKDAYS) + r"))"
    r"(?:\s+(?:до|в|к)\s+(?P<hour>[0-9]{1,2}):(?P<minute>[0-9]{2}))?(?!\w)"
)
DeadlinePeriod = Literal["overdue", "today", "within_three_days", "within_week", "later"]


def normalize(text: str) -> str:
    return text.casefold().replace("ё", "е")


def is_negated(text: str, position: int) -> bool:
    return NEGATION.search(text[:position]) is not None


def infer_deadline(title: str, description: str | None, *, reference: datetime) -> datetime | None:
    """Resolve a text deadline once using the local time of creation or text edit."""
    text = normalize(f"{title}\n{description or ''}")
    local_zone = reference.tzinfo or UTC
    candidates: list[datetime] = []
    for match in ISO.finditer(text):
        if is_negated(text, match.start()):
            continue
        try:
            if match["time"]:
                zone = (match["zone"] or "").upper()
                instant = datetime.fromisoformat(f"{match['date']}T{match['time']}{zone}")
                candidates.append(instant if instant.tzinfo else instant.replace(tzinfo=local_zone))
            else:
                candidates.append(datetime.combine(date.fromisoformat(match["date"]), time.max, local_zone))
        except ValueError:
            continue

    # A specific calendar date takes precedence over a relative phrase in the same text.
    if candidates:
        return min(candidates, key=lambda instant: instant.astimezone(UTC))

    for match in RELATIVE.finditer(text):
        if is_negated(text, match.start()):
            continue
        if match["days"]:
            days = int(match["days"])
        elif match["weekday"]:
            days = (WEEKDAYS[match["weekday"]] - reference.weekday()) % 7
        else:
            days = {"сегодня": 0, "завтра": 1, "послезавтра": 2}[match["phrase"]]
        try:
            deadline_time = time(int(match["hour"]), int(match["minute"])) if match["hour"] else time.max
            deadline_day = reference.date() + timedelta(days=days)
        except (ValueError, OverflowError):
            continue
        candidates.append(datetime.combine(deadline_day, deadline_time, local_zone))
    return min(candidates, default=None, key=lambda instant: instant.astimezone(UTC))


def deadline_period(deadline: datetime, now: datetime) -> DeadlinePeriod:
    deadline = deadline.astimezone(now.tzinfo)
    if deadline.astimezone(UTC) < now.astimezone(UTC):
        return "overdue"
    days_left = (deadline.date() - now.date()).days
    if days_left == 0:
        return "today"
    if days_left <= 3:
        return "within_three_days"
    if days_left <= 7:
        return "within_week"
    return "later"


def score_to_priority(score: int) -> Priority:
    for priority, threshold in THRESHOLDS.items():
        if score >= threshold:
            return priority
    return Priority.LOW


def word_signals(text: str) -> list[Signal]:
    signals: list[Signal] = []
    negated: list[str] = []
    positive_urgency_found = False
    for rule, (points, _) in URGENCY.items():
        positive: list[str] = []
        for match in WORD_RULES[rule].finditer(text):
            if is_negated(text, match.start()):
                if points > 0:
                    negated.append(match[0])
            else:
                positive.append(match[0])
        if positive and (points < 0 or not positive_urgency_found):
            signals.append(Signal(rule, points, ", ".join(dict.fromkeys(positive))))
            positive_urgency_found |= points > 0

    if negated:
        signals.append(Signal("negated_urgency", NEGATION_WEIGHT, ", ".join(dict.fromkeys(negated))))

    categories = 0
    for category in IMPORTANCE:
        matches = dict.fromkeys(
            match[0] for match in WORD_RULES[category].finditer(text)
            if not is_negated(text, match.start())
        )
        if matches:
            signals.append(Signal(
                f"importance_{category}",
                IMPORTANCE_WEIGHT if categories < IMPORTANCE_LIMIT else 0,
                ", ".join(matches),
            ))
            categories += 1
    return signals


def assess(
    title: str,
    description: str | None,
    *,
    now: datetime,
    deadline: datetime | None = None,
    manual_priority: Priority | None = None,
) -> Assessment:
    original = f"{title}\n{description or ''}".strip()
    text = normalize(original)
    signals = word_signals(text)
    if deadline is not None:
        period = deadline_period(deadline, now)
        signals.append(Signal(f"deadline_{period}", DEADLINE_WEIGHTS[period], period))

    tokens = TOKEN.findall(original)
    if re.search(r"!{2,}", original):
        signals.append(Signal("exclamations", STYLE_WEIGHTS["exclamations"], "!!"))
    caps = list(dict.fromkeys(word for word in tokens if len(word) >= 3 and word.isupper()))
    if caps:
        signals.append(Signal("caps", STYLE_WEIGHTS["caps"], ", ".join(caps)))
    repeated = re.search(r"\b(?:очень|([^\W\d_]{3,})\s+\1)\b", text)
    if repeated:
        signals.append(Signal("repetition", STYLE_WEIGHTS["repetition"], repeated[0]))

    words = TOKEN.findall(text)
    if len(words) == 2 and words[0] in HOUSEHOLD_ACTIONS and words[1] in HOUSEHOLD_NOUNS:
        signals.append(Signal("short_household", HOUSEHOLD_WEIGHT, " ".join(words)))

    score = sum(signal.points for signal in signals)
    return Assessment(
        priority=manual_priority or score_to_priority(score),
        source=PrioritySource.MANUAL if manual_priority else PrioritySource.AUTO,
        score=score,
        signals=signals,
    )


def rules() -> dict[str, object]:
    return {
        "urgency": {key: {"points": points, "words": words} for key, (points, words) in URGENCY.items()},
        "negated_urgency": {"points": NEGATION_WEIGHT, "negations": ["не", "ни"]},
        "importance": {
            "points_per_category": IMPORTANCE_WEIGHT,
            "max_categories": IMPORTANCE_LIMIT,
            "categories": IMPORTANCE,
        },
        "deadline": DEADLINE_WEIGHTS,
        "deadline_text_examples": ["2026-12-04", "до пятницы", "через 3 дня", "завтра до 18:00"],
        "style": STYLE_WEIGHTS,
        "short_household": {
            "points": HOUSEHOLD_WEIGHT, "actions": HOUSEHOLD_ACTIONS, "nouns": HOUSEHOLD_NOUNS,
        },
        "thresholds": {**THRESHOLDS, Priority.LOW: None},
    }

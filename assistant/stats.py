"""Статистика помощника для страницы в админке: сколько обращаются, о чём и находят ли ответ."""

from collections import Counter
from datetime import timedelta

from django.db.models import Sum
from django.utils import timezone

from core.languages import LANGUAGE_META

from .models import Answer, AssistantCounter

PERIODS = (7, 30, 90)
FOUND = (AssistantCounter.ANSWER, AssistantCounter.PAGE, AssistantCounter.LAW)
OUTCOMES = (
    (FOUND, "Показан готовый ответ, страница сайта или пункт закона"),
    ((AssistantCounter.SUGGEST,), "Предложены похожие темы"),
    ((AssistantCounter.NONE,), "Ответа нет, предложен оператор"),
    ((AssistantCounter.PERSONAL,), "Остановлен: в тексте личные данные"),
)
TOP_TOPICS = 10

# Размеры графиков (единицы SVG)
BAR_WIDTH = 320
COLUMN_HEIGHT = 120
COLUMN_STEP = 24


def _share(part: int, whole: int) -> int:
    return round(100 * part / whole) if whole else 0


def _outcome(label: str, count: int, questions: int) -> dict:
    return {"label": label, "count": count, "share": _share(count, questions)}


def _bars(items: list[tuple[str, int]]) -> list[dict]:
    """Горизонтальные полосы: длина — доля от самого большого значения."""
    top = max((count for _, count in items), default=0) or 1
    return [{"label": label, "count": count, "width": round(BAR_WIDTH * count / top, 1)} for label, count in items]


def _columns(counts: Counter, start, days: int) -> dict:
    """Столбцы «вопросов за день»; за 90 дней — по неделям, чтобы график оставался читаемым."""
    step = 7 if days > 31 else 1
    points = []
    for offset in range(0, days, step):
        first = start + timedelta(days=offset)
        last = min(first + timedelta(days=step - 1), start + timedelta(days=days - 1))
        total = sum(counts[first + timedelta(days=i)] for i in range((last - first).days + 1))
        points.append({"first": first, "last": last, "count": total})
    top = max((point["count"] for point in points), default=0)
    for number, point in enumerate(points):
        height = round(COLUMN_HEIGHT * point["count"] / top, 1) if top else 0
        point.update(x=number * COLUMN_STEP + 4, height=height, y=COLUMN_HEIGHT - height + 16)
        point["is_top"] = top > 0 and point["count"] == top and not any(p.get("is_top") for p in points[:number])
    return {"points": points, "width": len(points) * COLUMN_STEP, "height": COLUMN_HEIGHT + 16, "weekly": step > 1}


def collect(days: int) -> dict:
    today = timezone.localdate()
    start = today - timedelta(days=days - 1)
    rows = list(
        AssistantCounter.objects.filter(day__gte=start, day__lte=today)
        .values("day", "language", "event", "outcome", "topic")
        .annotate(total=Sum("count"))
    )
    events, outcomes, languages, topics, daily = Counter(), Counter(), Counter(), Counter(), Counter()
    for row in rows:
        total = row["total"]
        events[row["event"]] += total
        if row["event"] == AssistantCounter.ASK:
            outcomes[row["outcome"]] += total
            languages[row["language"]] += total
            daily[row["day"]] += total
        if row["topic"] and row["event"] in (AssistantCounter.ASK, AssistantCounter.VIEW):
            topics[row["topic"]] += total

    questions = events[AssistantCounter.ASK]
    labels = {answer.key: str(answer) for answer in Answer.objects.filter(key__in=topics)}
    helpful, unhelpful = events[AssistantCounter.HELPFUL], events[AssistantCounter.UNHELPFUL]
    found = sum(outcomes[name] for name in FOUND)
    return {
        "days": days,
        "start": start,
        "end": today,
        "is_empty": not rows,
        "opened": events[AssistantCounter.OPEN],
        "questions": questions,
        "found_share": _share(found, questions),
        "operator": events[AssistantCounter.OPERATOR],
        "helpful": helpful,
        "unhelpful": unhelpful,
        "helpful_share": _share(helpful, helpful + unhelpful),
        "outcomes": [
            {
                "label": label,
                "count": (count := sum(outcomes[name] for name in names)),
                "share": _share(count, questions),
            }
            for names, label in OUTCOMES
        ],
        "languages": _bars([(meta["name_local"], languages[code]) for code, meta in LANGUAGE_META.items()]),
        "topics": _bars([(labels.get(key, key), count) for key, count in topics.most_common(TOP_TOPICS)]),
        "daily": _columns(daily, start, days),
        "bar_width": BAR_WIDTH,
    }

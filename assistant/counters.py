"""Обезличенные счётчики помощника: «событие — сколько раз за день». Больше ничего не хранится."""

import logging

from django.db import DatabaseError, transaction
from django.db.models import F
from django.utils import timezone

from .models import AssistantCounter

logger = logging.getLogger(__name__)


def bump(language: str, event: str, outcome: str = "", topic: str = "") -> None:
    """Прибавляет единицу. Сбой счётчика не мешает ответить посетителю."""
    row = {
        "day": timezone.localdate(),
        "language": language,
        "event": event,
        "outcome": outcome,
        "topic": topic,
    }
    # update() и bulk_create() не посылают сигналов: сохранённые копии страниц не сбрасываются
    try:
        with transaction.atomic():
            if AssistantCounter.objects.filter(**row).update(count=F("count") + 1):
                return
            AssistantCounter.objects.bulk_create([AssistantCounter(**row)], ignore_conflicts=True)
            AssistantCounter.objects.filter(**row).update(count=F("count") + 1)
    except DatabaseError:
        logger.warning("Счётчик помощника не записан", exc_info=True)

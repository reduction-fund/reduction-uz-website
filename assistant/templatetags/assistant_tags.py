"""Кнопка и окно помощника на страницах сайта."""

import logging

from django import template
from django.db import DatabaseError, transaction
from django.utils.translation import get_language

from assistant.models import AssistantSettings
from core.languages import LANGUAGE_META

logger = logging.getLogger(__name__)
register = template.Library()


@register.inclusion_tag("assistant/widget.html")
def assistant_widget(page=None):
    """Разметка помощника. Если он выключен или недоступен, страница показывается без него."""
    lang = get_language()
    try:
        with transaction.atomic():
            options = AssistantSettings.load()
    except DatabaseError:
        logger.warning("Настройки помощника недоступны", exc_info=True)
        return {"enabled": False}
    return {
        "enabled": options.enabled and lang in LANGUAGE_META,
        "options": options,
        "lang": lang,
        "page_id": getattr(page, "pk", None) or "",
    }

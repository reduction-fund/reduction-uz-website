from django.utils.translation import get_language

from .languages import LANGUAGE_META


def site_context(request):
    lang = (get_language() or "").lower()
    meta = LANGUAGE_META.get(lang, {})
    return {
        "current_lang": lang,
        "current_lang_meta": meta,
        "html_lang": meta.get("hreflang", lang),
    }

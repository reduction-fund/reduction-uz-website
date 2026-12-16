"""Первичная настройка пустой базы: языки, главные страницы и базовые разделы.

Команда идемпотентна: повторный запуск ничего не дублирует.
Тексты страниц не заполняются — только названия разделов на четырёх языках.

    python manage.py bootstrap_site --hostname reduction.uz
"""

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import transaction
from wagtail.models import Locale, Page, Site

from core.models import SiteSettings
from home.models import HomePage

# Названия базовых разделов. Остальная структура создаётся в CMS.
SECTIONS = {
    "news": {
        "model": "news.NewsIndexPage",
        "slug": "news",
        "titles": {"uz-latn": "Yangiliklar", "uz-cyrl": "Янгиликлар", "ru": "Новости", "en": "News"},
    },
    "documents": {
        "model": "site_documents.DocumentIndexPage",
        "slug": "documents",
        "titles": {"uz-latn": "Hujjatlar", "uz-cyrl": "Ҳужжатлар", "ru": "Документы", "en": "Documents"},
    },
    "contacts": {
        "model": "pages.ContactPage",
        "slug": "contacts",
        "titles": {"uz-latn": "Aloqa", "uz-cyrl": "Алоқа", "ru": "Контакты", "en": "Contacts"},
    },
}

HOME_TITLES = {"uz-latn": "Bosh sahifa", "uz-cyrl": "Бош саҳифа", "ru": "Главная", "en": "Home"}

# Наименование Фонда. Требует подтверждения (см. docs/OPEN_QUESTIONS.md).
ORG_NAMES = {
    "uz_latn": "Kambagʻallikni qisqartirish davlat maqsadli jamgʻarmasi",
    "uz_cyrl": "Камбағалликни қисқартириш давлат мақсадли жамғармаси",
    "ru": "Государственный целевой фонд по сокращению бедности",
    "en": "State Targeted Fund for Poverty Reduction",
}


class Command(BaseCommand):
    help = "Создаёт языки, главные страницы и базовые разделы на четырёх языках."

    def add_arguments(self, parser):
        parser.add_argument("--hostname", default="localhost")
        parser.add_argument("--port", type=int, default=80)

    @transaction.atomic
    def handle(self, *args, **options):
        locales = self._ensure_locales()
        default = locales[settings.LANGUAGE_CODE]
        home = self._ensure_home(default, options["hostname"], options["port"])

        homes = {settings.LANGUAGE_CODE: home}
        for code, locale in locales.items():
            if code == settings.LANGUAGE_CODE:
                continue
            # Главные страницы разных языков — соседи в дереве, slug у них разный
            # (в адресе не участвует: язык задаётся префиксом /ru/, /en/ ...).
            homes[code] = self._ensure_translation(home, locale, HOME_TITLES[code], None)

        for key, spec in SECTIONS.items():
            source = self._ensure_section(homes[settings.LANGUAGE_CODE], spec, settings.LANGUAGE_CODE)
            for code, locale in locales.items():
                if code != settings.LANGUAGE_CODE:
                    self._ensure_translation(source, locale, spec["titles"][code], spec["slug"])
            self.stdout.write(f"  раздел «{key}»: готов")

        site_settings = SiteSettings.load()
        changed = False
        for suffix, name in ORG_NAMES.items():
            field = f"org_name_{suffix}"
            if not getattr(site_settings, field):
                setattr(site_settings, field, name)
                changed = True
        if changed:
            site_settings.save()

        self.stdout.write(self.style.SUCCESS("Готово. Структуру разделов дополняйте в CMS: /admin/"))

    def _ensure_locales(self):
        locales = {}
        for code, _name in settings.LANGUAGES:
            locale, _ = Locale.objects.get_or_create(language_code=code)
            locales[code] = locale
        # Wagtail при установке создаёт локаль "en" — она уже в списке LANGUAGES.
        return locales

    def _ensure_home(self, locale, hostname, port):
        root = Page.get_first_root_node()
        home = HomePage.objects.filter(locale=locale, depth=2).first()
        if home is None:
            home = HomePage(title=HOME_TITLES[locale.language_code], slug="home", locale=locale)
            # Стандартная страница-заглушка Wagtail занимает slug "home" — убираем её.
            for stub in Page.objects.filter(depth=2).exclude(content_type__model="homepage"):
                if not stub.get_children().exists():
                    Site.objects.filter(root_page=stub).delete()
                    stub.delete()
            root.add_child(instance=home)
            home.save_revision().publish()
            self.stdout.write("  главная страница создана")
        site = Site.objects.filter(is_default_site=True).first()
        if site is None:
            Site.objects.create(
                hostname=hostname, port=port, root_page=home, is_default_site=True, site_name="reduction.uz"
            )
        elif site.root_page_id != home.pk:
            site.root_page = home
            site.hostname = hostname
            site.port = port
            site.save()
        return home

    def _ensure_section(self, home, spec, code):
        from django.apps import apps

        model = apps.get_model(spec["model"])
        existing = model.objects.child_of(home).first()
        if existing is not None:
            return existing
        page = model(title=spec["titles"][code], slug=spec["slug"], locale=home.locale, show_in_menus=True)
        home.add_child(instance=page)
        page.save_revision().publish()
        return page

    def _ensure_translation(self, source, locale, title, slug):
        existing = source.get_translation_or_none(locale)
        if existing is not None:
            return existing.specific
        copy = source.specific.copy_for_translation(locale, copy_parents=False, alias=False)
        copy.title = title
        if slug:
            copy.slug = slug
        copy.save()
        copy.save_revision().publish()
        return copy

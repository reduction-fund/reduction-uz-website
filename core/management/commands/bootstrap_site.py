"""Первичная настройка пустой базы: языки, главные страницы и структура разделов сайта.

Создаёт 7 разделов главного меню и их подразделы на четырёх языках (по карте сайта,
согласованной с Фондом). Тексты страниц не заполняются — только названия; содержимое
вносится редакторами в CMS.

Команда идемпотентна: существующие страницы не изменяются и не дублируются, поэтому
её можно запускать повторно (например, после удаления раздела — он будет создан заново).

    python manage.py bootstrap_site --hostname reduction.uz
"""

from django.apps import apps
from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import transaction
from wagtail.models import Locale, Page, Site

from core.models import SiteSettings
from home.models import HomePage

LANGS = ("uz-latn", "uz-cyrl", "ru", "en")
HOME_TITLES = {"uz-latn": "Boş sahifa", "uz-cyrl": "Бош саҳифа", "ru": "Главная", "en": "Home"}


def item(slug, model, uz, cy, ru, en, **extra):
    return {"slug": slug, "model": model, "titles": dict(zip(LANGS, (uz, cy, ru, en), strict=True)), **extra}


STANDARD = "pages.StandardPage"
PEOPLE = "pages.PersonListPage"
NEWS = "news.NewsIndexPage"
DOCS = "site_documents.DocumentIndexPage"

# Карта сайта: раздел → подразделы. Порядок здесь = порядок в меню.
STRUCTURE = [
    item(
        "fund", "pages.SectionPage", "Jamğarma haqida", "Жамғарма ҳақида", "О Фонде", "About the Fund",
        icon="building",
        children=[
            item("about", STANDARD, "Jamğarma haqida", "Жамғарма ҳақида", "О Фонде", "About the Fund"),
            item("tasks", STANDARD, "Vazifa va funksiyalar", "Вазифа ва функциялар", "Задачи и функции",
                 "Tasks and functions"),
            item("structure", STANDARD, "Taşkiliy tuzilma", "Ташкилий тузилма", "Структура организации",
                 "Organizational structure"),
            item("leadership", PEOPLE, "Rahbariyat", "Раҳбарият", "Руководство", "Leadership"),
            item("central-office", PEOPLE, "Markaziy apparat", "Марказий аппарат", "Центральный аппарат",
                 "Central office"),
            item("regional-representatives", PEOPLE, "Hududiy vakillar", "Ҳудудий вакиллар",
                 "Региональные представители", "Regional representatives"),
        ],
    ),
    item(
        "activity", "pages.SectionPage", "Faoliyat", "Фаолият", "Деятельность", "Activities",
        icon="briefcase",
        children=[
            item("partners", STANDARD, "Hamkorlarimiz", "Ҳамкорларимиз", "Наши партнёры", "Our partners"),
            item("tenders", "tenders.TenderIndexPage", "Tender va tanlovlar", "Тендер ва танловлар",
                 "Тендеры и конкурсы", "Tenders and competitions"),
            item("anti-corruption", STANDARD, "Korrupsiyaga qarşi kuraşiş", "Коррупцияга қарши курашиш",
                 "Противодействие коррупции", "Anti-corruption"),
        ],
    ),
    item(
        "services", "pages.SectionPage", "Davlat xizmatlari", "Давлат хизматлари", "Государственные услуги",
        "Public services",
        icon="hand",
        children=[
            item("public-services", STANDARD, "Davlat xizmatlarini körsatiş", "Давлат хизматларини кўрсатиш",
                 "Оказание государственных услуг", "Provision of public services"),
            item("e-services", STANDARD, "Elektron davlat xizmatlari", "Электрон давлат хизматлари",
                 "Электронные государственные услуги", "Electronic public services"),
            item("online-mahalla", "pages.LinkPage", "«Onlayn mahalla» elektron platformasi",
                 "«Онлайн маҳалла» электрон платформаси", "Электронная платформа «Онлайн махалла»",
                 "“Online Mahalla” e-platform", link_url="https://online-mahalla.uz/"),
            item("loan", STANDARD, "Ssuda", "Ссуда", "Ссуда", "Loans"),
            item("subsidy", STANDARD, "Subsidiya", "Субсидия", "Субсидия", "Subsidies"),
            item("grant", STANDARD, "Grant va kompensatsiya", "Грант ва компенсация", "Грант и компенсация",
                 "Grants and compensation"),
        ],
    ),
    item(
        "documents", "pages.SectionPage", "Hujjatlar", "Ҳужжатлар", "Документы", "Documents",
        icon="document",
        children=[
            item("privacy-policy", STANDARD, "Maxfiylik siyosati", "Махфийлик сиёсати",
                 "Политика конфиденциальности", "Privacy policy"),
            item("legislation", DOCS, "Jamğarma faoliyatiga oid normativ-huquqiy hujjatlar",
                 "Жамғарма фаолиятига оид норматив-ҳуқуқий ҳужжатлар",
                 "Нормативно-правовые акты, касающиеся деятельности Фонда",
                 "Legal acts on the Fund’s activities"),
            item("repealed", DOCS, "Öz kuçini yöqotgan hujjatlar", "Ўз кучини йўқотган ҳужжатлар",
                 "Утратившие силу документы", "Repealed documents", show_on_home=False),
            item("reports", DOCS, "Hisobot", "Ҳисобот", "Отчёт", "Reports"),
        ],
    ),
    item(
        "digital", "pages.SectionPage", "Raqamli hukumat", "Рақамли ҳукумат", "Цифровое правительство",
        "Digital government",
        icon="laptop",
        children=[
            item("open-data", STANDARD, "Oçiq maʼlumotlar", "Очиқ маълумотлар", "Открытые данные", "Open data"),
            item("e-government", STANDARD, "Elektron hukumat", "Электрон ҳукумат", "Электронное правительство",
                 "E-government"),
            item("key-indicators", STANDARD, "Jamğarmaning asosiy körsatkiçlari",
                 "Жамғарманинг асосий кўрсаткичлари", "Основные показатели Фонда", "Key indicators of the Fund"),
        ],
    ),
    item(
        "press", "pages.SectionPage", "Matbuot markazi", "Матбуот маркази", "Пресс-центр", "Press centre",
        icon="megaphone",
        children=[
            item("faq", STANDARD, "Köp beriladigan savollar", "Кўп бериладиган саволлар",
                 "Часто задаваемые вопросы", "Frequently asked questions"),
            item("glossary", STANDARD, "Sohaga oid atamalar luğati", "Соҳага оид атамалар луғати",
                 "Глоссарий отраслевых терминов", "Glossary of terms"),
            item("press-service", STANDARD, "Axborot xizmati bilan boğlaniş", "Ахборот хизмати билан боғланиш",
                 "Связаться с информационной службой", "Contact the press service"),
            item("news", NEWS, "Yangiliklar", "Янгиликлар", "Новости", "News"),
            item("blog", "blog.BlogIndexPage", "Videoblog", "Видеоблог", "Видеоблог", "Video blog"),
            item("speeches", NEWS, "Rahbariyat bayonotlari va çiqişlari", "Раҳбарият баёнотлари ва чиқишлари",
                 "Заявления и выступления руководства", "Statements and speeches by the leadership"),
            item("events", "news.EventIndexPage", "Tadbirlar taqvimi", "Тадбирлар тақвими", "Календарь событий",
                 "Events calendar"),
            item("meetings", NEWS, "Yiğilişlar", "Йиғилишлар", "Заседания", "Meetings"),
            item("press-conferences", NEWS, "Matbuot anjumanlari", "Матбуот анжуманлари", "Пресс-конференции",
                 "Press conferences"),
            item("press-releases", NEWS, "Press-relizlar", "Пресс-релизлар", "Пресс-релизы", "Press releases"),
        ],
    ),
    item(
        "contact", "pages.SectionPage", "Aloqa", "Алоқа", "Контакты", "Contacts",
        icon="phone",
        children=[
            item("contacts", "pages.ContactPage", "Kontaktlar", "Контактлар", "Контакты", "Contacts"),
            item("surveys", STANDARD, "Sörovnomalar", "Сўровномалар", "Опросы", "Surveys"),
            item("feedback", STANDARD, "Qayta aloqa", "Қайта алоқа", "Обратная связь", "Feedback"),
            item("bank-details", STANDARD, "Bank rekvizitlari", "Банк реквизитлари", "Банковские реквизиты",
                 "Bank details"),
            item("anti-corruption-appeal", STANDARD, "Korrupsiya böyiça murojaat", "Коррупция бўйича мурожаат",
                 "Обращение по противодействию коррупции", "Report corruption",
                 body=[("telegram_bot", None)]),
        ],
    ),
]  # fmt: skip

# Плитки быстрого доступа на главной: путь «раздел/подраздел», иконка и (необязательно)
# короткая подпись на 4 языках — длинные названия страниц плохо помещаются в плитку.
QUICK_LINKS = [
    ("services/loan", "coins", None),
    ("services/subsidy", "percent", None),
    ("services/grant", "gift", None),
    ("services/online-mahalla", "globe", ("Onlayn mahalla", "Онлайн маҳалла", "Онлайн махалла", "Online Mahalla")),
    (
        "contact/anti-corruption-appeal",
        "shield",
        ("Korrupsiya haqida xabar beriş", "Коррупция ҳақида хабар бериш", "Сообщить о коррупции", "Report corruption"),
    ),
    ("contact/contacts", "phone", None),
]
ANTICORRUPTION_PAGE = "contact/anti-corruption-appeal"

# Официальное наименование Фонда (как на gov.uz/mj), подтверждено заказчиком.
ORG_NAMES = {
    "uz_latn": "Özbekiston Respublikasi Kambağallikni qisqartiriş davlat maqsadli jamğarmasi",
    "uz_cyrl": "Ўзбекистон Республикаси Камбағалликни қисқартириш давлат мақсадли жамғармаси",
    "ru": "Государственный целевой фонд сокращения бедности Республики Узбекистан",
    "en": "State Targeted Fund for Poverty Reduction of the Republic of Uzbekistan",
}

PAGE_FIELDS = ("icon", "link_url", "show_on_home", "body")


class Command(BaseCommand):
    help = "Создаёт языки, главные страницы и структуру разделов сайта на четырёх языках."

    def add_arguments(self, parser):
        parser.add_argument("--hostname", default="localhost")
        parser.add_argument("--port", type=int, default=80)

    @transaction.atomic
    def handle(self, *args, **options):
        self.created = 0
        locales = self._ensure_locales()
        default_code = settings.LANGUAGE_CODE
        home = self._ensure_home(locales[default_code], options["hostname"], options["port"])
        homes = {default_code: home}
        for code, locale in locales.items():
            if code != default_code:
                # Главные страницы языков — соседи в дереве; язык в адресе задаётся префиксом /ru/, /en/ …
                homes[code] = self._ensure_translation(home, locale, HOME_TITLES[code], None)

        pages = {}  # «раздел/подраздел» → {язык: страница}
        for section in STRUCTURE:
            pages[section["slug"]] = self._ensure_everywhere(section, homes, locales)
            for child in section["children"]:
                parents = pages[section["slug"]]
                pages[f"{section['slug']}/{child['slug']}"] = self._ensure_everywhere(child, parents, locales)
        self._ensure_quick_links(homes, pages)
        self._ensure_settings(pages)
        done = f"Готово. Создано страниц: {self.created}. Редактирование: /{settings.ADMIN_PATH}/"
        self.stdout.write(self.style.SUCCESS(done))

    # ------------------------------------------------------------------

    def _ensure_locales(self):
        # Wagtail при установке создаёт локаль "en" — она уже в списке LANGUAGES.
        return {code: Locale.objects.get_or_create(language_code=code)[0] for code, _name in settings.LANGUAGES}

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
            self.created += 1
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

    def _ensure_everywhere(self, spec, parents, locales):
        """Создаёт страницу на основном языке и её переводы. Возвращает {язык: страница}."""
        default_code = settings.LANGUAGE_CODE
        source = self._ensure_page(parents[default_code], spec)
        result = {default_code: source}
        if source is None:
            return result
        for code, locale in locales.items():
            if code != default_code and parents.get(code) is not None:
                result[code] = self._ensure_translation(source, locale, spec["titles"][code], spec["slug"])
        return result

    def _ensure_page(self, parent, spec):
        if parent is None:
            return None
        model = apps.get_model(spec["model"])
        # child_of() не полагается на счётчик потомков в памяти (он мог устареть).
        existing = Page.objects.child_of(parent).filter(slug=spec["slug"]).first()
        if existing is not None:
            existing = existing.specific
            if not isinstance(existing, model):
                self.stderr.write(
                    f"  пропущено: «{existing.url_path}» уже занят страницей другого типа "
                    f"({existing._meta.verbose_name}); переименуйте или удалите её и запустите команду снова"
                )
                return None
            return existing
        page = model(
            title=spec["titles"][parent.locale.language_code],
            slug=spec["slug"],
            locale=parent.locale,
            show_in_menus=True,
            **{field: spec[field] for field in PAGE_FIELDS if field in spec},
        )
        parent.add_child(instance=page)
        page.save_revision().publish()
        self.created += 1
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
        self.created += 1
        return copy

    def _ensure_quick_links(self, homes, pages):
        for code, stale_home in homes.items():
            # Перечитываем страницу: у объекта в памяти устарели сведения о дереве (число потомков),
            # и сохранение такой копии «отрезало» бы разделы от главной.
            home = HomePage.objects.get(pk=stale_home.pk)
            if home.quick_links:
                continue  # плитки уже настроены редактором
            links = []
            for path, icon, short_titles in QUICK_LINKS:
                page = pages.get(path, {}).get(code)
                if page is not None:
                    title = dict(zip(LANGS, short_titles, strict=True))[code] if short_titles else ""
                    links.append(("link", {"page": page, "url": "", "title": title, "icon": icon}))
            if links:
                home.quick_links = links
                home.save_revision().publish()

    def _ensure_settings(self, pages):
        site_settings = SiteSettings.load()
        changed = False
        for suffix, name in ORG_NAMES.items():
            field = f"org_name_{suffix}"
            if not getattr(site_settings, field):
                setattr(site_settings, field, name)
                changed = True
        anticorruption = pages.get(ANTICORRUPTION_PAGE, {}).get(settings.LANGUAGE_CODE)
        if site_settings.anticorruption_page_id is None and anticorruption is not None:
            site_settings.anticorruption_page = anticorruption
            changed = True
        if changed:
            site_settings.save()

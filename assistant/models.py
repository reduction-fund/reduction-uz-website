"""Помощник на сайте: готовые ответы, нормативные акты, настройки и обезличенные счётчики.

Помощник ничего не сочиняет: он находит подходящий готовый ответ или страницу сайта.
Тексты ответов правятся в админке («Помощник → Ответы»), основание каждого ответа —
пункты нормативного акта. Вопросы посетителей не сохраняются.
"""

from django.core.exceptions import ValidationError
from django.db import models
from modelcluster.fields import ParentalKey
from modelcluster.models import ClusterableModel
from wagtail.admin.panels import (
    FieldPanel,
    FieldRowPanel,
    HelpPanel,
    InlinePanel,
    MultiFieldPanel,
    ObjectList,
    TabbedInterface,
)
from wagtail.contrib.settings.models import BaseGenericSetting, register_setting
from wagtail.fields import RichTextField
from wagtail.models import Orderable

from core.icons import ICON_CHOICES
from core.languages import field_suffix
from core.models import LANG_LABELS, translated_value

ANSWER_FEATURES = ["bold", "ol", "ul", "link", "document-link"]
ANSWER_ICONS = [
    *ICON_CHOICES,
    ("clock", "Часы, сроки"),
    ("map-pin", "Место на карте"),
    ("search", "Поиск"),
    ("sliders", "Подбор"),
    ("telegram", "Telegram"),
    ("undo", "Возврат"),
]


class LegalSource(models.Model):
    """Нормативный акт, на пункты которого ссылаются ответы. Обновляется вручную."""

    key = models.SlugField("Код", unique=True, help_text="Служебное имя латиницей, например act158.")
    title_uz_latn = models.CharField("Название", max_length=300)
    title_uz_cyrl = models.CharField("Название", max_length=300, blank=True)
    title_ru = models.CharField("Название", max_length=300, blank=True)
    title_en = models.CharField("Название", max_length=300, blank=True)
    url = models.URLField("Ссылка на lex.uz", help_text="Например: https://lex.uz/docs/-7428395")
    edition_date = models.DateField(
        "Дата редакции", null=True, blank=True, help_text="От какого числа редакция, по которой составлены ответы."
    )
    checked_at = models.DateField(
        "Сверено с lex.uz", null=True, blank=True, help_text="Когда ответы последний раз сверяли с текстом акта."
    )
    text = models.TextField(
        "Текст акта на узбекском языке",
        blank=True,
        help_text="Скопируйте с lex.uz: каждый абзац с новой строки, пункты начинаются с номера («95. …»). "
        "По этому тексту помощник показывает точную цитату пункта.",
    )
    anchors = models.JSONField("Ссылки на пункты", default=dict, blank=True, editable=False)

    panels = [
        MultiFieldPanel(
            [
                FieldPanel("title_uz_latn", heading="Özbekça"),
                FieldPanel("title_uz_cyrl", heading="Ўзбекча"),
                FieldPanel("title_ru", heading="Русский"),
                FieldPanel("title_en", heading="English"),
            ],
            heading="Название",
        ),
        FieldPanel("url"),
        FieldRowPanel([FieldPanel("edition_date"), FieldPanel("checked_at")]),
        FieldPanel("text"),
        FieldPanel("key"),
    ]

    class Meta:
        verbose_name = "Нормативный акт"
        verbose_name_plural = "Нормативные акты"
        ordering = ["key"]

    def __str__(self) -> str:
        return self.title_ru or self.title_uz_latn

    @property
    def title(self) -> str:
        return translated_value(self, "title")


def _label_field():
    return models.CharField("Название (текст кнопки)", max_length=90, blank=True, help_text="Коротко: до 40 знаков.")


def _facts_field():
    return models.TextField(
        "Главное",
        blank=True,
        help_text="По одному на строку, в виде «Размер: до 50 БРВ». Рядом с числом БРВ помощник сам "
        "покажет сумму в сумах.",
    )


def _text_field():
    return RichTextField("Ответ", blank=True, features=ANSWER_FEATURES)


def _questions_field():
    return models.TextField(
        "Как об этом спрашивают",
        blank=True,
        help_text="По одному вопросу на строку, простыми словами. По ним помощник узнаёт вопрос посетителя.",
    )


class Answer(ClusterableModel):
    """Готовый ответ помощника на четырёх языках."""

    ATTACH_CHOICES = [
        ("", "Ничего"),
        ("contacts", "Контакты Фонда (из «Сведений о Фонде»)"),
        ("operator", "Кнопка «Написать оператору»"),
        ("anticorruption", "Кнопка антикоррупционного бота"),
        ("amounts", "Действующие БРВ и МРОТ (из настроек помощника)"),
    ]

    key = models.SlugField(
        "Код", max_length=60, unique=True, help_text="Служебное имя латиницей. После создания лучше не менять."
    )
    live = models.BooleanField(
        "Показывать", default=True, help_text="Снимите отметку, чтобы скрыть ответ, не удаляя его."
    )
    on_home = models.BooleanField("В главном меню помощника", default=False)
    sort_order = models.PositiveIntegerField("Порядок", default=100)
    icon = models.CharField("Иконка", max_length=20, choices=ANSWER_ICONS, default="info")
    source = models.ForeignKey(
        LegalSource,
        verbose_name="Нормативный акт",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="answers",
    )
    points = models.CharField(
        "Пункты акта",
        max_length=200,
        blank=True,
        help_text="На чём основан ответ, например: 95–106. Показывается в карточке «Правовое основание».",
    )
    page = models.ForeignKey(
        "wagtailcore.Page",
        verbose_name="Страница сайта",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        help_text="Ссылка «Подробнее на сайте». Выберите страницу на любом языке — откроется её перевод.",
    )
    attach = models.CharField("Добавить к ответу", max_length=20, blank=True, choices=ATTACH_CHOICES)

    # Название — текст кнопки
    label_uz_latn = _label_field()
    label_uz_cyrl = _label_field()
    label_ru = _label_field()
    label_en = _label_field()
    # Главное: «название: значение» по строкам
    facts_uz_latn = _facts_field()
    facts_uz_cyrl = _facts_field()
    facts_ru = _facts_field()
    facts_en = _facts_field()
    # Текст ответа
    text_uz_latn = _text_field()
    text_uz_cyrl = _text_field()
    text_ru = _text_field()
    text_en = _text_field()
    # Как об этом спрашивают
    questions_uz_latn = _questions_field()
    questions_uz_cyrl = _questions_field()
    questions_ru = _questions_field()
    questions_en = _questions_field()

    def _lang_panels(code: str):  # noqa: N805 — вызывается при определении класса
        suffix = field_suffix(code)
        names = ("label", "facts", "text", "questions")
        return ObjectList([FieldPanel(f"{name}_{suffix}") for name in names], heading=LANG_LABELS[code])

    edit_handler = TabbedInterface(
        [
            _lang_panels("uz-latn"),
            _lang_panels("uz-cyrl"),
            _lang_panels("ru"),
            _lang_panels("en"),
            ObjectList(
                [
                    HelpPanel("<p>Общее для всех языков: основание, ссылки и место в меню.</p>"),
                    MultiFieldPanel([FieldPanel("source"), FieldPanel("points")], heading="Правовое основание"),
                    FieldPanel("page"),
                    FieldPanel("attach"),
                    InlinePanel("links", heading="Кнопки под ответом", label="Кнопка"),
                    MultiFieldPanel(
                        [
                            FieldPanel("live"),
                            FieldPanel("on_home"),
                            FieldPanel("sort_order"),
                            FieldPanel("icon"),
                            FieldPanel("key"),
                        ],
                        heading="Показ",
                    ),
                ],
                heading="Основание и связи",
            ),
        ]
    )
    del _lang_panels

    class Meta:
        verbose_name = "Ответ помощника"
        verbose_name_plural = "Ответы помощника"
        ordering = ["sort_order", "key"]

    def __str__(self) -> str:
        return self.label_ru or self.label_uz_latn or self.key

    def clean(self):
        super().clean()
        if not any(getattr(self, f"label_{field_suffix(code)}") for code in LANG_LABELS):
            raise ValidationError("Заполните название хотя бы на одном языке.")

    def value(self, name: str, lang: str | None = None) -> str:
        return translated_value(self, name, lang)

    @property
    def label(self) -> str:
        return self.value("label")


class AnswerLink(Orderable):
    """Кнопка под ответом: переход к другому ответу."""

    answer = ParentalKey(Answer, on_delete=models.CASCADE, related_name="links")
    target = models.ForeignKey(Answer, verbose_name="Ответ", on_delete=models.CASCADE, related_name="+")

    panels = [FieldPanel("target")]

    class Meta(Orderable.Meta):
        verbose_name = "Кнопка"
        verbose_name_plural = "Кнопки"

    def __str__(self) -> str:
        return str(self.target)


NAMES = {
    "uz_latn": "Jamğarma yordamçisi",
    "uz_cyrl": "Жамғарма ёрдамчиси",
    "ru": "Помощник Фонда",
    "en": "Fund Assistant",
}
GREETINGS = {
    "uz_latn": "Assalomu alaykum! Qanday yordam olsa bölişini, ariza beriş va ssudani qaytariş tartibini "
    "tuşuntiraman. Mavzuni tanlang yoki savolingizni yozing.",
    "uz_cyrl": "Ассалому алайкум! Қандай ёрдам олса бўлишини, ариза бериш ва ссудани қайтариш тартибини "
    "тушунтираман. Мавзуни танланг ёки саволингизни ёзинг.",
    "ru": "Здравствуйте! Подскажу, какую помощь можно получить, как подать заявку и как вернуть ссуду. "
    "Выберите тему или напишите вопрос.",
    "en": "Hello! I can explain what support is available, how to apply and how to repay a loan. "
    "Choose a topic or type your question.",
}


def _name_field(suffix: str):
    return models.CharField("Имя", max_length=60, default=NAMES[suffix])


def _greeting_field(suffix: str):
    return models.TextField("Приветствие", max_length=400, default=GREETINGS[suffix])


@register_setting(icon="help")
class AssistantSettings(BaseGenericSetting):
    """Настройки помощника на сайте."""

    enabled = models.BooleanField(
        "Помощник включён", default=True, help_text="Если снять отметку, кнопка помощника исчезнет с сайта."
    )
    name_uz_latn = _name_field("uz_latn")
    name_uz_cyrl = _name_field("uz_cyrl")
    name_ru = _name_field("ru")
    name_en = _name_field("en")
    greeting_uz_latn = _greeting_field("uz_latn")
    greeting_uz_cyrl = _greeting_field("uz_cyrl")
    greeting_ru = _greeting_field("ru")
    greeting_en = _greeting_field("en")
    operator_url = models.URLField(
        "Чат с оператором",
        blank=True,
        default="https://t.me/KQDMJ_chatbot",
        help_text="Куда ведёт кнопка «Написать оператору». Пустое поле убирает кнопку.",
    )
    base_amount = models.PositiveIntegerField(
        "БРВ, сумов",
        null=True,
        blank=True,
        help_text="Базовая расчётная величина. По ней помощник переводит «до 50 БРВ» в сумы. "
        "Пустое поле — суммы в сумах не показываются.",
    )
    min_wage = models.PositiveIntegerField("МРОТ, сумов", null=True, blank=True)
    amounts_since = models.DateField("Действуют с", null=True, blank=True)
    amounts_url = models.URLField("Документ об установлении БРВ и МРОТ", blank=True)

    panels = [
        FieldPanel("enabled"),
        FieldPanel("operator_url"),
        MultiFieldPanel(
            [
                FieldRowPanel([FieldPanel("base_amount"), FieldPanel("min_wage")]),
                FieldRowPanel([FieldPanel("amounts_since"), FieldPanel("amounts_url")]),
            ],
            heading="Величины для расчёта (обновляйте, когда их меняют указом Президента)",
        ),
        *[
            MultiFieldPanel([FieldPanel(f"name_{suffix}"), FieldPanel(f"greeting_{suffix}")], heading=heading)
            for suffix, heading in (
                ("uz_latn", "Özbekça"),
                ("uz_cyrl", "Ўзбекча"),
                ("ru", "Русский"),
                ("en", "English"),
            )
        ],
    ]

    class Meta:
        verbose_name = "Помощник на сайте"

    @property
    def name(self) -> str:
        return translated_value(self, "name")

    @property
    def greeting(self) -> str:
        return translated_value(self, "greeting")


class AssistantCounter(models.Model):
    """Обезличенный счётчик за день: сколько раз произошло событие. Текстов и адресов здесь нет."""

    OPEN, ASK, VIEW, OPERATOR, HELPFUL, UNHELPFUL = "open", "ask", "view", "operator", "yes", "no"
    # Итоги вопроса (поле outcome)
    ANSWER, PAGE, LAW, SUGGEST, NONE, PERSONAL = "answer", "page", "law", "suggest", "none", "personal"

    wagtail_reference_index_ignore = True

    day = models.DateField("День")
    language = models.CharField("Язык", max_length=10)
    event = models.CharField("Событие", max_length=10)
    outcome = models.CharField("Итог", max_length=10, blank=True)
    topic = models.CharField("Тема", max_length=60, blank=True)
    count = models.PositiveIntegerField("Количество", default=0)

    class Meta:
        verbose_name = "Счётчик помощника"
        verbose_name_plural = "Счётчики помощника"
        constraints = [
            models.UniqueConstraint(
                fields=["day", "language", "event", "outcome", "topic"], name="assistant_counter_unique"
            )
        ]

    def __str__(self) -> str:
        return f"{self.day} {self.language} {self.event} {self.outcome} {self.topic}: {self.count}"

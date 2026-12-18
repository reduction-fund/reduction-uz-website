"""Блоки содержимого страниц (StreamField), общие для всех типов страниц."""

from wagtail import blocks
from wagtail.contrib.table_block.blocks import TableBlock as GridTableBlock
from wagtail.contrib.typed_table_block.blocks import TypedTableBlock
from wagtail.documents.blocks import DocumentChooserBlock
from wagtail.embeds.blocks import EmbedBlock
from wagtail.images.blocks import ImageBlock, ImageChooserBlock

from .icons import ICON_CHOICES

RICH_FEATURES = [
    "h2",
    "h3",
    "h4",
    "bold",
    "italic",
    "ol",
    "ul",
    "hr",
    "link",
    "document-link",
    "blockquote",
    "superscript",
    "subscript",
]
INLINE_FEATURES = ["bold", "italic", "link", "document-link"]


class HeadingBlock(blocks.StructBlock):
    text = blocks.CharBlock(label="Текст заголовка", max_length=200)
    level = blocks.ChoiceBlock(
        label="Уровень",
        choices=[("h2", "Заголовок 2"), ("h3", "Заголовок 3"), ("h4", "Заголовок 4")],
        default="h2",
    )

    class Meta:
        icon = "title"
        label = "Заголовок"
        template = "blocks/heading.html"


class FigureBlock(blocks.StructBlock):
    image = ImageBlock(label="Изображение")
    caption = blocks.CharBlock(label="Подпись", required=False, max_length=300)

    class Meta:
        icon = "image"
        label = "Изображение"
        template = "blocks/figure.html"


class DocumentItemBlock(blocks.StructBlock):
    document = DocumentChooserBlock(label="Файл")
    title = blocks.CharBlock(label="Название (если отличается от названия файла)", required=False)


class DocumentListBlock(blocks.StructBlock):
    heading = blocks.CharBlock(label="Заголовок списка", required=False)
    documents = blocks.ListBlock(DocumentItemBlock(), label="Файлы")

    class Meta:
        icon = "doc-full"
        label = "Файлы для скачивания"
        template = "blocks/document_list.html"


class TableBlock(blocks.StructBlock):
    caption = blocks.CharBlock(label="Название таблицы", required=False)
    table = TypedTableBlock(
        [
            ("text", blocks.CharBlock(label="Текст")),
            ("number", blocks.DecimalBlock(label="Число")),
            ("rich_text", blocks.RichTextBlock(label="Форматированный текст", features=INLINE_FEATURES)),
        ],
        label="Таблица",
    )

    class Meta:
        icon = "table"
        label = "Таблица"
        template = "blocks/table.html"


class QuoteBlock(blocks.StructBlock):
    text = blocks.TextBlock(label="Цитата")
    author = blocks.CharBlock(label="Автор", required=False)

    class Meta:
        icon = "openquote"
        label = "Цитата"
        template = "blocks/quote.html"


class NoticeBlock(blocks.StructBlock):
    style = blocks.ChoiceBlock(
        label="Тип",
        choices=[("info", "Информация"), ("important", "Важно")],
        default="info",
    )
    text = blocks.RichTextBlock(label="Текст", features=INLINE_FEATURES)

    class Meta:
        icon = "warning"
        label = "Объявление"
        template = "blocks/notice.html"


class AccordionItemBlock(blocks.StructBlock):
    title = blocks.CharBlock(label="Вопрос / заголовок")
    body = blocks.RichTextBlock(label="Ответ / текст", features=RICH_FEATURES)


class AccordionBlock(blocks.StructBlock):
    heading = blocks.CharBlock(label="Заголовок раздела", required=False)
    items = blocks.ListBlock(AccordionItemBlock(), label="Пункты")

    class Meta:
        icon = "list-ul"
        label = "Раскрывающийся список"
        template = "blocks/accordion.html"


class LinkCardBlock(blocks.StructBlock):
    title = blocks.CharBlock(label="Заголовок")
    description = blocks.TextBlock(label="Описание", required=False)
    page = blocks.PageChooserBlock(label="Страница сайта", required=False)
    url = blocks.URLBlock(label="Или внешняя ссылка", required=False)

    class Meta:
        icon = "link"
        label = "Карточка-ссылка"


class LinkCardsBlock(blocks.StructBlock):
    heading = blocks.CharBlock(label="Заголовок раздела", required=False)
    cards = blocks.ListBlock(LinkCardBlock(), label="Карточки")

    class Meta:
        icon = "grip"
        label = "Набор карточек-ссылок"
        template = "blocks/link_cards.html"


class VideoBlock(blocks.StructBlock):
    video = EmbedBlock(label="Ссылка на видео (YouTube и др.)")
    caption = blocks.CharBlock(label="Подпись", required=False)

    class Meta:
        icon = "media"
        label = "Видео"
        template = "blocks/video.html"


class StatItemBlock(blocks.StructBlock):
    value = blocks.CharBlock(label="Значение", max_length=40, help_text="Например: 12 500 или 98 %")
    label = blocks.CharBlock(label="Подпись", max_length=120)
    note = blocks.CharBlock(
        label="Пояснение", required=False, max_length=200, help_text="Например: на 1 января 2027 г."
    )


class StatsBlock(blocks.StructBlock):
    heading = blocks.CharBlock(label="Заголовок", required=False)
    items = blocks.ListBlock(StatItemBlock(), label="Показатели")

    class Meta:
        icon = "table"
        label = "Ключевые показатели"
        template = "blocks/stats.html"


class CallToActionBlock(blocks.StructBlock):
    """Заметный блок с кнопкой: «Сообщить о коррупции», «Получить услугу» и т.п."""

    title = blocks.CharBlock(label="Заголовок", max_length=150)
    text = blocks.TextBlock(label="Текст", required=False, max_length=500)
    button_text = blocks.CharBlock(label="Текст кнопки", max_length=60)
    page = blocks.PageChooserBlock(label="Страница сайта", required=False)
    url = blocks.URLBlock(label="Или внешняя ссылка", required=False)

    class Meta:
        icon = "pick"
        label = "Призыв к действию (кнопка)"
        template = "blocks/cta.html"

    def clean(self, value):
        value = super().clean(value)
        if not value.get("page") and not value.get("url"):
            from django.core.exceptions import ValidationError
            from wagtail.blocks import StructBlockValidationError

            raise StructBlockValidationError({"url": ValidationError("Укажите страницу сайта или внешнюю ссылку.")})
        return value


class QuickLinkBlock(blocks.StructBlock):
    """Плитка быстрого доступа на главной странице."""

    page = blocks.PageChooserBlock(label="Страница сайта", required=False)
    url = blocks.URLBlock(label="Или внешняя ссылка", required=False)
    title = blocks.CharBlock(
        label="Подпись", required=False, max_length=80, help_text="Если пусто — название выбранной страницы."
    )
    icon = blocks.ChoiceBlock(label="Иконка", choices=ICON_CHOICES, default="info")

    class Meta:
        icon = "link"
        label = "Плитка"

    def clean(self, value):
        value = super().clean(value)
        from django.core.exceptions import ValidationError
        from wagtail.blocks import StructBlockValidationError

        if not value.get("page") and not value.get("url"):
            raise StructBlockValidationError({"url": ValidationError("Укажите страницу сайта или внешнюю ссылку.")})
        if value.get("url") and not value.get("title"):
            raise StructBlockValidationError({"title": ValidationError("Для внешней ссылки укажите подпись.")})
        return value


class DataTableBlock(blocks.StructBlock):
    """Таблица с объединёнными ячейками (отчёты, сводные данные)."""

    caption = blocks.TextBlock(label="Название таблицы", required=False)
    unit = blocks.CharBlock(label="Единица измерения", required=False, max_length=60, help_text="Например: млн сум")
    header_rows = blocks.IntegerBlock(
        label="Строк в шапке таблицы",
        min_value=0,
        max_value=5,
        default=1,
        help_text="Сколько первых строк — заголовки столбцов.",
    )
    table = GridTableBlock(
        label="Таблица",
        table_options={"mergeCells": True, "contextMenu": True, "startRows": 4, "startCols": 3},
    )

    class Meta:
        icon = "table"
        label = "Таблица с объединением ячеек"
        template = "blocks/data_table.html"


class ProgramDetailBlock(blocks.StructBlock):
    label = blocks.CharBlock(label="Название пункта", max_length=80, help_text="Например: Цель, Примечание")
    text = blocks.RichTextBlock(label="Текст", features=RICH_FEATURES)


class ProgramCardBlock(blocks.StructBlock):
    title = blocks.CharBlock(label="Название вида помощи", max_length=400)
    amount = blocks.RichTextBlock(label="Размер", features=INLINE_FEATURES, required=False)
    details = blocks.ListBlock(ProgramDetailBlock(), label="Пункты", default=[])


class ProgramsBlock(blocks.StructBlock):
    """Карточки видов финансовой помощи: ссуда, субсидия, грант."""

    heading = blocks.CharBlock(label="Заголовок", required=False)
    cards = blocks.ListBlock(ProgramCardBlock(), label="Виды помощи")

    class Meta:
        icon = "list-ul"
        label = "Виды финансовой помощи"
        template = "blocks/programs.html"


class PartnerBlock(blocks.StructBlock):
    logo = ImageChooserBlock(label="Логотип", required=False)
    name = blocks.CharBlock(label="Название", max_length=250)
    description = blocks.TextBlock(label="Описание", required=False)
    url = blocks.URLBlock(label="Официальный сайт", required=False)


class PartnersBlock(blocks.StructBlock):
    heading = blocks.CharBlock(label="Заголовок группы", required=False)
    partners = blocks.ListBlock(PartnerBlock(), label="Партнёры")

    class Meta:
        icon = "group"
        label = "Партнёры"
        template = "blocks/partners.html"


class OrgUnitBlock(blocks.StructBlock):
    name = blocks.CharBlock(label="Подразделение / должность", max_length=300)
    staff = blocks.IntegerBlock(label="Штатная численность", required=False, min_value=0)


class OrgChartBlock(blocks.StructBlock):
    """Организационная структура: руководитель → заместитель → подразделения."""

    head = blocks.CharBlock(label="Руководитель", max_length=200)
    deputy = blocks.CharBlock(label="Заместитель", required=False, max_length=200)
    units = blocks.ListBlock(OrgUnitBlock(), label="Подразделения")
    note = blocks.TextBlock(label="Примечание", required=False)

    class Meta:
        icon = "site"
        label = "Организационная структура"
        template = "blocks/org_chart.html"


class DefinitionItemBlock(blocks.StructBlock):
    term = blocks.CharBlock(label="Термин / название", max_length=250)
    description = blocks.RichTextBlock(label="Описание / значение", features=RICH_FEATURES)


class DefinitionsBlock(blocks.StructBlock):
    """Словарь терминов или список «название — значение» (реквизиты, контакты)."""

    heading = blocks.CharBlock(label="Заголовок", required=False)
    style = blocks.ChoiceBlock(
        label="Вид",
        choices=[("glossary", "Словарь терминов (с алфавитным указателем)"), ("details", "Реквизиты / сведения")],
        default="details",
    )
    items = blocks.ListBlock(DefinitionItemBlock(), label="Пункты")

    class Meta:
        icon = "list-ol"
        label = "Термины / реквизиты"
        template = "blocks/definitions.html"


class LegalActBlock(blocks.StructBlock):
    title = blocks.CharBlock(label="Вид, дата и номер акта", max_length=300)
    name = blocks.CharBlock(label="Название акта", required=False, max_length=600)
    description = blocks.TextBlock(label="Краткое описание", required=False)
    url = blocks.URLBlock(label="Ссылка на текст (lex.uz)", required=False)


class LegalActsBlock(blocks.StructBlock):
    heading = blocks.CharBlock(label="Заголовок", required=False)
    items = blocks.ListBlock(LegalActBlock(), label="Нормативные акты")

    class Meta:
        icon = "doc-full-inverse"
        label = "Нормативные правовые акты"
        template = "blocks/legal_acts.html"


class TelegramBotBlock(blocks.StaticBlock):
    """Кнопка антикоррупционного Telegram-бота. Адрес бота берётся из настроек бота."""

    class Meta:
        icon = "mail"
        label = "Кнопка Telegram-бота (антикоррупция)"
        admin_text = (
            "Выводит кнопку «Написать в Telegram-бот». Адрес бота подставляется автоматически "
            "из «Настройки → Telegram-бот». Пока бот не настроен, блок не показывается."
        )
        template = "blocks/telegram_bot.html"


class BodyBlock(blocks.StreamBlock):
    heading = HeadingBlock()
    paragraph = blocks.RichTextBlock(label="Текст", features=RICH_FEATURES, icon="pilcrow")
    image = FigureBlock()
    documents = DocumentListBlock()
    table = TableBlock()
    quote = QuoteBlock()
    notice = NoticeBlock()
    accordion = AccordionBlock()
    link_cards = LinkCardsBlock()
    stats = StatsBlock()
    cta = CallToActionBlock()
    telegram_bot = TelegramBotBlock()
    video = VideoBlock()
    data_table = DataTableBlock()
    programs = ProgramsBlock()
    partners = PartnersBlock()
    org_chart = OrgChartBlock()
    definitions = DefinitionsBlock()
    legal_acts = LegalActsBlock()

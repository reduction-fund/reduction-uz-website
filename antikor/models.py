"""Антикоррупционный Telegram-бот: настройки, собеседники, обращения и переписка."""

from django.db import models
from django.utils import timezone
from wagtail.admin.panels import FieldPanel, MultiFieldPanel
from wagtail.contrib.settings.models import BaseGenericSetting, register_setting

from .forms import TelegramBotSettingsForm
from .texts import REGIONS, language_label, region_name


@register_setting(icon="mail")
class TelegramBotSettings(BaseGenericSetting):
    """Настройки бота. Изменять могут только суперпользователи (или кому выдано право)."""

    enabled = models.BooleanField(
        "Бот включён",
        default=True,
        help_text="Если выключить, бот перестанет отвечать (обращения не принимаются).",
    )
    token = models.CharField(
        "Токен бота",
        max_length=120,
        blank=True,
        help_text="Выдаёт @BotFather при создании бота. После сохранения не показывается.",
    )
    bot_username = models.CharField(
        "Имя бота в Telegram",
        max_length=64,
        blank=True,
        help_text="По нему на сайте строится ссылка t.me/… на бота. Можно указать до ввода токена; "
        "после проверки токена имя подставится автоматически.",
    )
    operator_chat_id = models.BigIntegerField(
        "Telegram ID ответственного сотрудника",
        null=True,
        blank=True,
        help_text="Ему приходят обращения, и он отвечает на них прямо в Telegram. "
        "Чтобы узнать свой ID, отправьте боту команду /id.",
    )

    panels = [
        MultiFieldPanel(
            [
                FieldPanel("enabled"),
                FieldPanel("token"),
                FieldPanel("clear_token"),
                FieldPanel("bot_username"),
            ],
            heading="Бот",
        ),
        FieldPanel("operator_chat_id"),
    ]
    base_form_class = TelegramBotSettingsForm

    class Meta:
        verbose_name = "Telegram-бот (антикоррупция)"

    @property
    def bot_url(self) -> str:
        return f"https://t.me/{self.bot_username}" if self.bot_username else ""


class Chat(models.Model):
    """Собеседник бота и его текущий шаг заполнения обращения."""

    chat_id = models.BigIntegerField("Telegram ID", unique=True)
    username = models.CharField("Имя пользователя", max_length=64, blank=True)
    telegram_name = models.CharField("Имя в Telegram", max_length=200, blank=True)
    language = models.CharField("Язык", max_length=10, blank=True)
    state = models.CharField("Шаг", max_length=20, blank=True)
    draft = models.JSONField("Черновик обращения", default=dict, blank=True)
    active_appeal = models.ForeignKey(
        "Appeal", verbose_name="Текущее обращение", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Собеседник бота"
        verbose_name_plural = "Собеседники бота"

    def __str__(self) -> str:
        return f"@{self.username}" if self.username else str(self.chat_id)


class Appeal(models.Model):
    chat = models.ForeignKey(Chat, verbose_name="Собеседник", on_delete=models.PROTECT, related_name="appeals")
    created_at = models.DateTimeField("Дата", default=timezone.now, db_index=True)
    language = models.CharField("Язык", max_length=10)
    full_name = models.CharField("Ф. И. О.", max_length=200)
    phone = models.CharField("Телефон", max_length=32)
    region = models.CharField("Регион", max_length=32, choices=[(code, names["ru"][1]) for code, names in REGIONS])
    text = models.TextField("Текст обращения")
    telegram_username = models.CharField("Telegram", max_length=64, blank=True)
    telegram_user_id = models.BigIntegerField("Telegram ID", null=True, blank=True)
    operator_card_message_id = models.BigIntegerField(
        "Карточка у сотрудника", null=True, blank=True, editable=False, help_text="Пусто, если ещё не доставлена."
    )

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Обращение"
        verbose_name_plural = "Обращения (антикоррупция)"

    def __str__(self) -> str:
        return f"Обращение №{self.pk}"

    @property
    def number(self) -> int:
        return self.pk

    @property
    def region_label(self) -> str:
        return region_name(self.region, "ru")

    region_label.fget.short_description = "Регион"

    @property
    def language_label(self) -> str:
        return language_label(self.language)

    language_label.fget.short_description = "Язык"


class AppealMessage(models.Model):
    """Сообщение переписки по обращению (уточнения заявителя и ответы сотрудника)."""

    class Direction(models.TextChoices):
        FROM_CITIZEN = "in", "От заявителя"
        TO_CITIZEN = "out", "Ответ сотрудника"

    appeal = models.ForeignKey(Appeal, on_delete=models.CASCADE, related_name="messages")
    direction = models.CharField("Направление", max_length=3, choices=Direction.choices)
    kind = models.CharField("Тип", max_length=20, default="text")
    text = models.TextField("Текст или подпись", blank=True)
    created_at = models.DateTimeField("Дата", default=timezone.now)

    class Meta:
        ordering = ["created_at", "pk"]
        verbose_name = "Сообщение по обращению"
        verbose_name_plural = "Сообщения по обращениям"

    def __str__(self) -> str:
        return f"{self.get_direction_display()} · обращение №{self.appeal_id}"


class MessageLink(models.Model):
    """Связь сообщения в Telegram с обращением.

    В чате сотрудника: ответ (Reply) на такое сообщение бот пересылает заявителю.
    В чате заявителя: ответ (Reply) на сообщение сотрудника бот прикрепляет к нужному обращению.
    """

    chat_id = models.BigIntegerField()
    message_id = models.BigIntegerField()
    appeal = models.ForeignKey(Appeal, on_delete=models.CASCADE, related_name="+")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["chat_id", "message_id"], name="antikor_message_link_unique")]

    def __str__(self) -> str:
        return f"Сообщение {self.message_id} в чате {self.chat_id} → обращение №{self.appeal_id}"

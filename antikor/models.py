"""Антикоррупционный Telegram-бот: настройки, собеседники, обращения и переписка."""

from django.db import models
from django.utils import timezone
from wagtail.admin.panels import FieldPanel, MultiFieldPanel
from wagtail.contrib.settings.models import BaseGenericSetting, register_setting

from .fields import EncryptedJSONField, EncryptedTextField
from .forms import TelegramBotSettingsForm
from .texts import REGIONS, district_name, language_label, location_name, region_name


def parse_telegram_ids(raw: str) -> list[int]:
    """«123, 456» → [123, 456]; нечисловые элементы пропускаются (форма их не пропустит)."""
    result = []
    for item in (raw or "").replace(";", ",").replace(" ", ",").split(","):
        item = item.strip()
        if item.lstrip("-").isdigit():
            result.append(int(item))
    return result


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
    group_id = models.BigIntegerField(
        "ID группы для обращений",
        null=True,
        blank=True,
        help_text="Закрытая супергруппа с включёнными темами (Topics), где бот — администратор с правом "
        "«Управление темами». ID начинается с -100. Чтобы узнать его, отправьте в группе команду /id.",
    )
    reviewer_ids = models.CharField(
        "Telegram ID ответственных",
        max_length=500,
        blank=True,
        help_text="Через запятую. Только сообщения этих людей в темах обращений отправляются заявителям, "
        "и только они могут брать обращения в работу и закрывать их. Членство в группе прав не даёт. "
        "Свой ID можно узнать, отправив боту /id в личном чате.",
    )
    service_topic_id = models.BigIntegerField("Тема служебных уведомлений", null=True, blank=True, editable=False)
    service_topic_group_id = models.BigIntegerField(null=True, blank=True, editable=False)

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
        MultiFieldPanel(
            [FieldPanel("group_id"), FieldPanel("reviewer_ids")], heading="Группа для работы с обращениями"
        ),
    ]
    base_form_class = TelegramBotSettingsForm

    class Meta:
        verbose_name = "Telegram-бот (антикоррупция)"

    @property
    def reviewer_id_list(self) -> list[int]:
        return parse_telegram_ids(self.reviewer_ids)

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
    # Черновик содержит Ф. И. О., телефон и текст — хранится зашифрованным.
    draft = EncryptedJSONField("Черновик обращения", default=dict, blank=True)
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
    class Status(models.TextChoices):
        NEW = "new", "Новое"
        IN_PROGRESS = "in_progress", "В работе"
        CLOSED = "closed", "Закрыто"

    OPEN_STATUSES = (Status.NEW, Status.IN_PROGRESS)

    chat = models.ForeignKey(Chat, verbose_name="Собеседник", on_delete=models.PROTECT, related_name="appeals")
    created_at = models.DateTimeField("Дата", default=timezone.now, db_index=True)
    language = models.CharField("Язык", max_length=10)
    # Персональные данные хранятся зашифрованными (см. antikor/crypto.py).
    full_name = EncryptedTextField("Ф. И. О.")
    phone = EncryptedTextField("Телефон")
    region = models.CharField("Регион", max_length=32, choices=[(code, names["ru"][1]) for code, names in REGIONS])
    # Код района или города из antikor/districts.py; пусто — обращения, поданные до шага «Район».
    district = models.CharField("Район или город", max_length=40, blank=True, default="")
    text = EncryptedTextField("Текст обращения")
    telegram_username = models.CharField("Telegram", max_length=64, blank=True)
    telegram_user_id = models.BigIntegerField("Telegram ID", null=True, blank=True)

    status = models.CharField("Статус", max_length=20, choices=Status.choices, default=Status.NEW, db_index=True)
    assigned_reviewer_id = models.BigIntegerField("Telegram ID ответственного", null=True, blank=True)
    assigned_reviewer_name = models.CharField("Ответственный", max_length=200, blank=True)
    taken_at = models.DateTimeField("Взято в работу", null=True, blank=True)
    closed_at = models.DateTimeField("Закрыто", null=True, blank=True)
    closed_by_name = models.CharField("Кем закрыто", max_length=200, blank=True)

    # Тема (Topic) обращения в группе ответственных и карточка в ней.
    topic_group_id = models.BigIntegerField("Группа", null=True, blank=True, editable=False)
    topic_id = models.BigIntegerField("Тема в группе", null=True, blank=True, editable=False)
    card_message_id = models.BigIntegerField("Карточка в теме", null=True, blank=True, editable=False)
    topic_attempts = models.PositiveSmallIntegerField(default=0, editable=False)
    topic_next_attempt_at = models.DateTimeField(null=True, blank=True, editable=False)
    topic_error = models.CharField("Ошибка создания темы", max_length=300, blank=True, editable=False)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Обращение"
        verbose_name_plural = "Обращения (антикоррупция)"
        permissions = [
            ("view_personal_data", "Может видеть персональные данные заявителей (Ф. И. О., телефон, тексты)"),
        ]
        indexes = [models.Index(fields=["topic_group_id", "topic_id"], name="antikor_appeal_topic")]

    def __str__(self) -> str:
        return f"Обращение №{self.pk}"

    @property
    def number(self) -> int:
        return self.pk

    @property
    def is_open(self) -> bool:
        return self.status in self.OPEN_STATUSES

    @property
    def short_name(self) -> str:
        """«Иванов Иван Иванович» → «Иванов И.И.» (для названия темы)."""
        parts = (self.full_name or "").split()
        if not parts:
            return ""
        initials = "".join(f"{part[0]}." for part in parts[1:3] if part[0].isalpha())
        return f"{parts[0]} {initials}".strip()

    @property
    def telegram_label(self) -> str:
        return f"@{self.telegram_username}" if self.telegram_username else "@имя не задано"

    telegram_label.fget.short_description = "Telegram"

    @property
    def region_label(self) -> str:
        return region_name(self.region, "ru")

    region_label.fget.short_description = "Регион"

    @property
    def district_label(self) -> str:
        return district_name(self.region, self.district, "ru") if self.district else "—"

    district_label.fget.short_description = "Район или город"

    @property
    def location_label(self) -> str:
        return location_name(self.region, self.district, "ru")

    @property
    def language_label(self) -> str:
        return language_label(self.language)

    language_label.fget.short_description = "Язык"


class AppealMessage(models.Model):
    """Сообщение переписки по обращению.

    Сначала сообщение сохраняется (статус «ожидает отправки»), затем отправляется;
    если Telegram недоступен, бот повторяет попытки (см. AppealBot.process_pending).
    """

    class Sender(models.TextChoices):
        APPLICANT = "applicant", "Заявитель"
        REVIEWER = "reviewer", "Ответственный"
        SYSTEM = "system", "Уведомление бота"

    class Delivery(models.TextChoices):
        PENDING = "pending", "Ожидает отправки"
        SENT = "sent", "Доставлено"
        FAILED = "failed", "Не доставлено"
        INTERNAL = "internal", "Не отправляется"

    appeal = models.ForeignKey(Appeal, on_delete=models.CASCADE, related_name="messages")
    sender_type = models.CharField("Отправитель", max_length=12, choices=Sender.choices, default=Sender.APPLICANT)
    sender_tg_id = models.BigIntegerField("Telegram ID отправителя", null=True, blank=True)
    sender_name = models.CharField("Имя отправителя", max_length=200, blank=True)
    kind = models.CharField("Тип", max_length=20, default="text")
    file_id = models.CharField("Файл в Telegram", max_length=255, blank=True)
    text = EncryptedTextField("Текст или подпись", blank=True)
    is_internal = models.BooleanField("Служебная заметка", default=False)
    # db_default — чтобы прежняя версия бота могла писать в таблицу во время обновления и отката.
    media_group_id = models.CharField("Альбом в Telegram", max_length=64, blank=True, default="", db_default="")
    applicant_msg_id = models.BigIntegerField("Сообщение в чате заявителя", null=True, blank=True)
    group_msg_id = models.BigIntegerField("Сообщение в группе", null=True, blank=True)
    reply_to = models.ForeignKey(
        "self", verbose_name="Ответ на", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    update_id = models.BigIntegerField("Telegram update_id", null=True, blank=True)
    delivery_status = models.CharField(
        "Доставка", max_length=10, choices=Delivery.choices, default=Delivery.SENT, db_index=True
    )
    attempts = models.PositiveSmallIntegerField("Попыток отправки", default=0)
    next_attempt_at = models.DateTimeField(null=True, blank=True)
    last_error = models.CharField("Ошибка доставки", max_length=300, blank=True)
    delivered_at = models.DateTimeField("Доставлено", null=True, blank=True)
    created_at = models.DateTimeField("Дата", default=timezone.now)

    class Meta:
        ordering = ["created_at", "pk"]
        verbose_name = "Сообщение по обращению"
        verbose_name_plural = "Сообщения по обращениям"
        constraints = [
            # Одно и то же сообщение Telegram не может попасть в переписку дважды.
            models.UniqueConstraint(
                fields=["appeal", "applicant_msg_id"],
                condition=models.Q(sender_type="applicant"),
                name="antikor_message_unique_applicant_msg",
            ),
            models.UniqueConstraint(
                fields=["appeal", "group_msg_id"],
                condition=models.Q(sender_type="reviewer"),
                name="antikor_message_unique_group_msg",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.get_sender_type_display()} · обращение №{self.appeal_id}"


class ProcessedUpdate(models.Model):
    """Обработанные обновления Telegram: повторно доставленное обновление не обрабатывается дважды."""

    update_id = models.BigIntegerField(primary_key=True)
    processed_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        verbose_name = "Обработанное обновление Telegram"
        verbose_name_plural = "Обработанные обновления Telegram"

    def __str__(self) -> str:
        return str(self.update_id)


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

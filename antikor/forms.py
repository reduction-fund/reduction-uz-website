import re

from django import forms
from django.conf import settings
from django.core.exceptions import ValidationError
from wagtail.admin.forms import WagtailAdminModelForm

from .telegram import TelegramAPI, TelegramError, TelegramNetworkError

TOKEN_RE = re.compile(r"^\d{5,}:[A-Za-z0-9_-]{30,}$")
# Имя бота в Telegram: 5–32 символа, латинские буквы, цифры и подчёркивание, оканчивается на «bot».
USERNAME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]{3,31}$")
USERNAME_PREFIX_RE = re.compile(r"^(?:https?://)?(?:t\.me/|telegram\.me/)|^@", re.IGNORECASE)


class TelegramBotSettingsForm(WagtailAdminModelForm):
    """Форма настроек бота: токен не показывается, пустое поле оставляет прежний токен."""

    token = forms.CharField(
        label="Токен бота",
        required=False,
        strip=True,
        widget=forms.PasswordInput(render_value=False, attrs={"autocomplete": "off"}),
    )
    clear_token = forms.BooleanField(label="Удалить сохранённый токен", required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._saved_token = self.instance.token if self.instance and self.instance.pk else ""
        hints = ["Выдаёт @BotFather (команда /newbot или /token)."]
        if self._saved_token:
            hints.append("Токен сохранён. Оставьте поле пустым, чтобы не менять его.")
        else:
            hints.append("Токен не задан — бот не запущен.")
        if getattr(settings, "TELEGRAM_BOT_TOKEN", ""):
            hints.append("Внимание: на сервере задана переменная TELEGRAM_BOT_TOKEN — бот использует её.")
        self.fields["token"].help_text = " ".join(hints)
        if not self._saved_token:
            self.fields.pop("clear_token", None)

    def clean_bot_username(self):
        username = USERNAME_PREFIX_RE.sub("", (self.cleaned_data.get("bot_username") or "").strip()).strip("/")
        if username and (not USERNAME_RE.match(username) or not username.lower().endswith("bot")):
            raise ValidationError("Укажите имя бота, например Jamgarma_antikor_bot (можно со ссылкой t.me/…).")
        return username

    def clean_group_id(self):
        group_id = self.cleaned_data.get("group_id")
        if group_id is not None and not str(group_id).startswith("-100"):
            raise ValidationError(
                "ID супергруппы начинается с -100, например -1001234567890. Отправьте в группе команду /id — "
                "бот покажет точное значение. Если ID без -100, включите в группе темы (Topics): "
                "Telegram превратит её в супергруппу с новым ID."
            )
        return group_id

    def clean_reviewer_ids(self):
        raw = self.cleaned_data.get("reviewer_ids") or ""
        ids = []
        for item in re.split(r"[\s,;]+", raw.strip()):
            if not item:
                continue
            if not item.isdigit():
                raise ValidationError(f"«{item}» — не Telegram ID. Укажите числа через запятую, например 123456789.")
            if item not in ids:
                ids.append(item)
        return ", ".join(ids)

    def clean_token(self):
        token = self.cleaned_data.get("token", "")
        if not token:
            return ""
        if not TOKEN_RE.match(token):
            raise ValidationError("Похоже, это не токен бота. Он выглядит так: 123456789:AAH…")
        api = TelegramAPI(token, base_url=settings.TELEGRAM_API_BASE, timeout=10)
        try:
            me = api.get_me()
        except TelegramNetworkError:
            # Нет связи с Telegram (например, при работе без интернета): сохраняем без проверки.
            self._checked_username = None
        except TelegramError as exc:
            raise ValidationError("Telegram не принял этот токен. Проверьте, что он скопирован полностью.") from exc
        else:
            self._checked_username = me.get("username", "")
        return token

    def save(self, commit=True):
        instance = super().save(commit=False)
        new_token = self.cleaned_data.get("token", "")
        if new_token:
            instance.token = new_token
            username = getattr(self, "_checked_username", None)
            if username is not None:
                instance.bot_username = username
        elif self.cleaned_data.get("clear_token"):
            # Имя бота остаётся: ссылка на сайте по-прежнему ведёт к нему.
            instance.token = ""  # nosec B105 — очистка токена, а не пароль в коде
        else:
            instance.token = self._saved_token
        if commit:
            instance.save()
            self.save_m2m()
        return instance

"""Проверки конфигурации бота при запуске (`manage.py check`, в том числе перед развёртыванием)."""

from django.core.checks import Error, register

from . import crypto


@register()
def encryption_key_check(app_configs, **kwargs):
    """Без ключа шифрования приложение не должно запускаться: персональные данные не читаются и не пишутся."""
    try:
        crypto.validate_keys()
    except crypto.EncryptionKeyError as exc:
        return [
            Error(
                str(exc),
                hint="Добавьте ANTIKOR_ENCRYPTION_KEY в .env на сервере (см. docs/TELEGRAM_BOT.md). "
                'Сгенерировать: python3 -c "import base64, os; '
                'print(base64.urlsafe_b64encode(os.urandom(32)).decode())"',
                id="antikor.E001",
            )
        ]
    return []

"""Шифрование персональных данных обращений (Ф. И. О., телефон, тексты переписки).

Алгоритм — Fernet из библиотеки cryptography: AES-128-CBC + HMAC-SHA256, каждое значение
со своим случайным вектором инициализации. Ключ хранится только в переменной окружения
ANTIKOR_ENCRYPTION_KEY на сервере (файл .env), никогда — в базе данных и в Git.

Смена ключа (ротация): новый ключ — в ANTIKOR_ENCRYPTION_KEY, прежний — в
ANTIKOR_ENCRYPTION_OLD_KEYS; затем `manage.py antikor_encryption rotate` перешифрует
все записи новым ключом, и прежний ключ можно убрать. Подробно — docs/TELEGRAM_BOT.md.

Потеря ключа = потеря зашифрованных данных: восстановить их невозможно.
"""

from functools import lru_cache

from cryptography.fernet import Fernet, InvalidToken, MultiFernet
from django.conf import settings

PREFIX = "enc:v1:"


class EncryptionKeyError(Exception):
    """Ключ шифрования не задан или имеет неверный формат."""


class DecryptionError(Exception):
    """Значение зашифровано ключом, которого нет в настройках (ключ потерян или заменён)."""


def configured_keys() -> list[str]:
    current = (getattr(settings, "ANTIKOR_ENCRYPTION_KEY", "") or "").strip()
    old = [key.strip() for key in getattr(settings, "ANTIKOR_ENCRYPTION_OLD_KEYS", []) or [] if key.strip()]
    return ([current] if current else []) + old


@lru_cache(maxsize=4)
def _fernet_for(keys: tuple[str, ...]) -> MultiFernet:
    if not keys:
        raise EncryptionKeyError("Не задан ключ шифрования ANTIKOR_ENCRYPTION_KEY")
    try:
        return MultiFernet([Fernet(key.encode()) for key in keys])
    except (ValueError, TypeError) as exc:
        # Текст ошибки не содержит ключа.
        raise EncryptionKeyError("Ключ шифрования имеет неверный формат (нужен ключ Fernet, 44 символа)") from exc


def fernet() -> MultiFernet:
    return _fernet_for(tuple(configured_keys()))


def validate_keys() -> None:
    """Вызывает EncryptionKeyError, если ключ не задан или испорчен."""
    fernet()


def generate_key() -> str:
    return Fernet.generate_key().decode()


def is_encrypted(value) -> bool:
    return isinstance(value, str) and value.startswith(PREFIX)


def encrypt(value: str) -> str:
    # Строку, похожую на зашифрованную, тоже шифруем: иначе текст заявителя «enc:v1:…»
    # сохранился бы открытым и ломал бы чтение записи.
    if value is None or value == "":
        return value
    return PREFIX + fernet().encrypt(str(value).encode()).decode()


def decrypt(value):
    """Расшифровывает значение; строки без префикса (записи до включения шифрования) возвращает как есть."""
    if not is_encrypted(value):
        return value
    try:
        return fernet().decrypt(value[len(PREFIX) :].encode()).decode()
    except InvalidToken:
        raise DecryptionError(
            "Не удалось расшифровать данные обращения: ключ ANTIKOR_ENCRYPTION_KEY не подходит. "
            "Верните прежний ключ (см. docs/TELEGRAM_BOT.md, раздел о ключе шифрования)."
        ) from None


def rotate(value):
    """Перешифровывает значение текущим (первым) ключом."""
    if not is_encrypted(value):
        return encrypt(value)
    try:
        return PREFIX + fernet().rotate(value[len(PREFIX) :].encode()).decode()
    except InvalidToken:
        raise DecryptionError("Значение зашифровано неизвестным ключом") from None

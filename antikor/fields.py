"""Поля модели, которые хранятся в базе в зашифрованном виде (см. antikor/crypto.py).

В Python значение — обычная строка (или словарь), в базе — «enc:v1:<токен Fernet>».
Записи, сохранённые до включения шифрования, читаются как есть и шифруются при
следующем сохранении (а все сразу — миграцией 0005).

Ограничения: по зашифрованным полям нельзя искать и фильтровать (каждое значение
зашифровано со случайным вектором, одинаковые строки в базе различаются).
"""

import json

from django.db import models

from . import crypto


class EncryptedTextField(models.TextField):
    description = "Текст, зашифрованный в базе данных"

    def from_db_value(self, value, expression, connection):
        return crypto.decrypt(value)

    def get_prep_value(self, value):
        value = super().get_prep_value(value)
        return crypto.encrypt(value)


class EncryptedJSONField(models.TextField):
    """Словарь (JSON), зашифрованный в базе целиком. Используется для черновика обращения."""

    description = "JSON, зашифрованный в базе данных"

    def from_db_value(self, value, expression, connection):
        return self._load(value)

    def to_python(self, value):
        if isinstance(value, (dict, list)) or value is None:
            return value
        return self._load(value)

    def _load(self, value):
        if value is None or value == "":
            return value
        raw = crypto.decrypt(value)
        if isinstance(raw, (dict, list)):  # сериализатор SQLite/psycopg уже разобрал JSON
            return raw
        try:
            return json.loads(raw)
        except ValueError:
            return {}

    def get_prep_value(self, value):
        if value is None:
            return None
        return crypto.encrypt(json.dumps(value, ensure_ascii=False))

    def value_to_string(self, obj):
        return json.dumps(self.value_from_object(obj), ensure_ascii=False)

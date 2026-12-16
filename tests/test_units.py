import datetime

import pytest
from django.core.exceptions import ValidationError
from django.test import RequestFactory, override_settings
from django.utils import translation

from core.models import validate_map_embed_url
from core.security import client_ip
from core.templatetags.site_tags import ldate


@pytest.mark.parametrize(
    "lang,expected",
    [
        ("uz-latn", "16 dekabr 2026"),
        ("uz-cyrl", "16 декабр 2026"),
        ("ru", "16 декабря 2026"),
        ("en", "16 December 2026"),
    ],
)
def test_localized_date(lang, expected):
    with translation.override(lang):
        assert ldate(datetime.date(2026, 12, 16)) == expected


def test_map_url_validator():
    validate_map_embed_url("https://yandex.uz/map-widget/v1/?ll=69.2,41.3&z=16")
    with pytest.raises(ValidationError):
        validate_map_embed_url("https://evil.example.com/map")
    with pytest.raises(ValidationError):
        validate_map_embed_url("http://yandex.uz/map-widget/v1/")


def test_client_ip_ignores_forwarded_header_without_trusted_proxy():
    request = RequestFactory().get("/", REMOTE_ADDR="10.0.0.5", HTTP_X_FORWARDED_FOR="1.2.3.4")
    with override_settings(TRUSTED_PROXY_COUNT=0):
        assert client_ip(request) == "10.0.0.5"


def test_client_ip_uses_last_hop_behind_one_proxy():
    request = RequestFactory().get("/", REMOTE_ADDR="172.18.0.3", HTTP_X_FORWARDED_FOR="6.6.6.6, 203.0.113.7")
    with override_settings(TRUSTED_PROXY_COUNT=1):
        assert client_ip(request) == "203.0.113.7"


@pytest.mark.django_db
def test_setup_roles_creates_groups_without_superuser_rights():
    from django.contrib.auth.models import Group
    from django.core.management import call_command

    call_command("setup_roles", verbosity=0)
    names = set(Group.objects.values_list("name", flat=True))
    assert {"Авторы", "Переводчики", "Редакторы", "Администраторы"} <= names
    authors = Group.objects.get(name="Авторы")
    codes = set(authors.page_permissions.values_list("permission__codename", flat=True))
    assert codes == {"add_page"}
    assert "publish_page" not in codes


@pytest.mark.django_db
def test_translators_and_editors_can_use_translate_action():
    from django.contrib.auth import get_user_model
    from django.contrib.auth.models import Group
    from django.core.management import call_command

    call_command("setup_roles", verbosity=0)
    user_model = get_user_model()
    for role, expected in [("Авторы", False), ("Переводчики", True), ("Редакторы", True), ("Администраторы", True)]:
        user = user_model.objects.create_user(username=f"user-{expected}-{role}", password="x" * 16)
        user.groups.add(Group.objects.get(name=role))
        assert user.has_perm("simple_translation.submit_translation") is expected, role


def test_production_settings_are_hardened(monkeypatch):
    import importlib

    monkeypatch.setenv("DJANGO_SECRET_KEY", "x" * 60)
    module = importlib.import_module("config.settings.production")
    module = importlib.reload(module)
    assert module.DEBUG is False
    assert module.SESSION_COOKIE_SECURE and module.CSRF_COOKIE_SECURE
    assert module.SECURE_HSTS_SECONDS >= 31536000
    assert module.SECURE_SSL_REDIRECT is True
    assert module.WAGTAIL_2FA_REQUIRED is True
    assert "svg" not in module.WAGTAILIMAGES_EXTENSIONS
    assert not {"html", "htm", "svg", "js", "exe"} & set(module.WAGTAILDOCS_EXTENSIONS)


def test_production_settings_require_secret_key(monkeypatch):
    import importlib

    from django.core.exceptions import ImproperlyConfigured

    monkeypatch.delenv("DJANGO_SECRET_KEY", raising=False)
    with pytest.raises(ImproperlyConfigured):
        importlib.reload(importlib.import_module("config.settings.production"))

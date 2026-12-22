"""Nginx: кто считается посетителем за Cloudflare и какие страницы разрешено хранить."""

import ipaddress
import re
from pathlib import Path

import pytest

from core.pagecache import NGINX_STALE

NGINX = Path(__file__).resolve().parent.parent / "deploy/nginx"
CONF = (NGINX / "reduction.conf").read_text()
PAGES = CONF[CONF.rindex("    location / {") :]


def test_visitor_address_is_trusted_only_from_cloudflare_networks():
    text = (NGINX / "snippets/cloudflare.conf").read_text()
    networks = [ipaddress.ip_network(n) for n in re.findall(r"^set_real_ip_from (\S+);$", text, re.M)]
    assert len(networks) == text.count("set_real_ip_from") > 15
    assert {n.version for n in networks} == {4, 6}
    # Внутренние сети Docker и «любой адрес» доверенными быть не должны.
    assert all(n.is_global and n.prefixlen >= (12 if n.version == 4 else 29) for n in networks)
    assert "real_ip_header CF-Connecting-IP;" in text
    assert "include /etc/nginx/snippets/cloudflare.conf;" in CONF


def test_only_pages_marked_by_application_are_stored():
    rule = re.search(r"map \$upstream_http_x_cache \$page_not_shared \{(.+?)\}", CONF, re.S)[1]
    assert rule.split() == ["HIT", '"";', "MISS", '"";', "default", "1;"]
    assert "proxy_no_cache $has_session $page_not_shared;" in PAGES
    assert "proxy_cache_bypass $has_session;" in PAGES
    # Ответ с cookie Nginx не хранит, пока это правило не отключено.
    assert re.findall(r"proxy_ignore_headers (.+);", CONF) == ["Vary"]
    # Срок устаревшей копии задаёт только приложение: иначе снятая страница открывалась бы без конца.
    assert "proxy_cache_use_stale" not in CONF
    assert CONF.count("proxy_cache pages;") == 1


@pytest.mark.parametrize("cookie", ["__Host-sessionid=x", "a=1; __Host-sessionid=x", "messages=x", "a=1;messages=x"])
def test_staff_cookie_is_recognised(cookie):
    production = (NGINX.parent.parent / "config/settings/production.py").read_text()
    assert 'SESSION_COOKIE_NAME = "__Host-sessionid"' in production
    pattern = re.search(r'map \$http_cookie \$has_session \{\s*"~(.+?)" 1;', CONF)[1]
    assert re.search(pattern, cookie)
    assert not re.search(pattern, "__Host-csrftoken=x; old__Host-sessionid=x")


@pytest.mark.django_db
def test_application_limits_age_of_stored_pages(client, settings):
    settings.PAGE_CACHE_SECONDS = 60
    from django.core.cache import cache
    from django.core.management import call_command

    cache.clear()
    call_command("bootstrap_site", verbosity=0)
    for expected in ("MISS", "HIT"):
        response = client.get("/ru/")
        assert (response["X-Cache"], response["Cache-Control"]) == (expected, NGINX_STALE)
    for path in ("/ru/search/", "/ru/no-such-page/", "/ru/?x=1"):
        response = client.get(path)
        assert "X-Cache" not in response and NGINX_STALE not in response.get("Cache-Control", ""), path

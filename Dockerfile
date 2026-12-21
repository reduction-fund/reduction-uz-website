# syntax=docker/dockerfile:1
# Образ приложения reduction.uz: Django + Wagtail + Gunicorn.
# Секреты в образ не попадают: только через переменные окружения (.env).

FROM python:3.13-slim-trixie AS base
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    VIRTUAL_ENV=/opt/venv \
    PATH=/opt/venv/bin:$PATH

# ---------- сборка: зависимости и статика ----------
# Файлы переводов (.mo) хранятся в репозитории, поэтому gettext в образе не нужен.
FROM base AS build
RUN python -m venv /opt/venv
COPY requirements/ /tmp/requirements/
RUN pip install --require-virtualenv -r /tmp/requirements/lock.txt
WORKDIR /app
COPY . .
RUN DJANGO_SETTINGS_MODULE=config.settings.production DJANGO_SECRET_KEY=build-only-not-secret \
    python manage.py collectstatic --noinput \
    && chmod -R a+rX /app/staticfiles

# ---------- итоговый образ ----------
FROM base AS runtime
RUN groupadd --system --gid 10001 app \
    && useradd --system --uid 10001 --gid app --home-dir /app --shell /usr/sbin/nologin app
COPY --from=build /opt/venv /opt/venv
# Код принадлежит root и доступен приложению только на чтение.
COPY --from=build /app /app
# Каталог media — пустой и принадлежит app: collectstatic при сборке (от root) создаёт в нём
# .upload-tmp, а с владельцем root приложение не смогло бы принимать большие файлы (видео).
RUN rm -rf /app/media \
    && mkdir -p /app/media \
    && chown app:app /app/media \
    && chmod +x /app/docker/entrypoint.sh
WORKDIR /app
ENV DJANGO_SETTINGS_MODULE=config.settings.production \
    MEDIA_ROOT=/app/media \
    STATIC_ROOT=/app/staticfiles
USER app
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=40s --retries=3 \
    CMD ["python", "-c", "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/healthz/', timeout=4).status == 200 else 1)"]
ENTRYPOINT ["/app/docker/entrypoint.sh"]
CMD ["gunicorn", "--config", "deploy/gunicorn.conf.py", "config.wsgi:application"]

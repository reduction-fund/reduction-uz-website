"""Настройки Gunicorn. Значения можно переопределить переменными окружения."""

import multiprocessing
import os

bind = os.environ.get("GUNICORN_BIND", "0.0.0.0:8000")
workers = int(os.environ.get("GUNICORN_WORKERS", min(multiprocessing.cpu_count() * 2 + 1, 5)))
threads = int(os.environ.get("GUNICORN_THREADS", 2))
timeout = int(os.environ.get("GUNICORN_TIMEOUT", 30))
graceful_timeout = 30
keepalive = 5
# Перезапуск воркеров снижает влияние возможных утечек памяти.
max_requests = 1000
max_requests_jitter = 100
# Порт приложения доступен только из внутренней сети Docker (Nginx).
forwarded_allow_ips = "*"
accesslog = "-"
errorlog = "-"
loglevel = os.environ.get("GUNICORN_LOGLEVEL", "info")
# Heartbeat-файлы воркеров в памяти: рекомендация Gunicorn для Docker (файловая система только для чтения).
worker_tmp_dir = "/dev/shm"  # noqa: S108  # nosec B108
limit_request_line = 8190
# Управляющий сокет (gunicornc) не используется: файловая система контейнера только для чтения.
control_socket_disable = True

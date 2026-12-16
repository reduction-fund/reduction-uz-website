# Развёртывание на VPS

Публикация сайта и изменение DNS выполняются только после согласования с фондом.

## 1. Требования к серверу

| Параметр | Минимум | Рекомендуется |
|---|---|---|
| CPU | 2 vCPU | 2–4 vCPU |
| Память | 2 ГБ | 4 ГБ |
| Диск | 30 ГБ SSD | 60 ГБ SSD (рост медиафайлов и копий) |
| ОС | Ubuntu 24.04 LTS или Debian 13 | |
| Сеть | Публичный IPv4, открытые порты 80 и 443 | |

Желательно, чтобы VPS находился в Узбекистане (требования к размещению
государственных ресурсов уточнить у фонда) и чтобы провайдер делал снимки диска.

## 2. Подготовка сервера

```bash
# Обновления и автоматическая установка исправлений безопасности
sudo apt update && sudo apt full-upgrade -y
sudo apt install -y unattended-upgrades ufw git
sudo dpkg-reconfigure -plow unattended-upgrades
```

SSH только по ключам: в `/etc/ssh/sshd_config` установить
`PasswordAuthentication no`, `PermitRootLogin no`, затем `sudo systemctl reload ssh`.
Работать от отдельного пользователя с `sudo`.

Межсетевой экран:

```bash
sudo ufw default deny incoming
sudo ufw allow OpenSSH
sudo ufw allow 80/tcp
sudo ufw allow 443/tcp
sudo ufw enable
```

> Docker открывает опубликованные порты в обход ufw. В `docker-compose.yml`
> наружу публикуются только 80 и 443 (Nginx); база данных и приложение
> во внешнюю сеть не выходят.

Docker Engine и плагин Compose — из официального репозитория Docker:
https://docs.docker.com/engine/install/ubuntu/

## 3. Установка

```bash
sudo mkdir -p /opt/reduction && sudo chown "$USER" /opt/reduction
git clone https://github.com/reduction-fund/reduction-uz-website.git /opt/reduction
cd /opt/reduction
cp .env.example .env && chmod 600 .env
nano .env        # DJANGO_SECRET_KEY, POSTGRES_PASSWORD и прочее, см. ENVIRONMENT_VARIABLES.md
```

Сборка и запуск приложения (Nginx пока не запускается — нет сертификата):

```bash
docker compose build --pull
docker compose up -d db web scheduler
docker compose ps                     # web должен стать healthy
docker compose exec web python manage.py bootstrap_site --hostname reduction.uz --port 443
docker compose exec web python manage.py setup_roles
docker compose exec web python manage.py createsuperuser
```

## 4. DNS и сертификат

1. После согласования создать A-записи `reduction.uz` и `www.reduction.uz` → IP сервера.
   Проверить: `dig +short reduction.uz`.
2. Сначала пробный выпуск (тестовый сервер Let's Encrypt, без лимитов):

   ```bash
   STAGING=1 LETSENCRYPT_EMAIL=адрес@фонда ./deploy/scripts/init-letsencrypt.sh
   ```

3. Если прошло успешно — настоящий сертификат:

   ```bash
   LETSENCRYPT_EMAIL=адрес@фонда ./deploy/scripts/init-letsencrypt.sh
   ```

Сервис `certbot` продлевает сертификат автоматически (проверка дважды в сутки),
Nginx перечитывает его раз в 6 часов.

Проверить всю цепочку без DNS можно временным самоподписанным сертификатом:
`DUMMY_ONLY=1 ./deploy/scripts/init-letsencrypt.sh`.

## 5. Проверка после запуска

```bash
curl -I https://reduction.uz/healthz/          # 200
curl -I http://reduction.uz/                   # 301 на https
curl -sI https://reduction.uz/ru/ | grep -iE "strict-transport|content-security"
```

- Войти в CMS `https://reduction.uz/admin/`, настроить 2FA (приложение-аутентификатор).
- Заполнить «Настройки → Сведения о Фонде» на всех языках (после подтверждения данных).
- Проверить SSL: https://www.ssllabs.com/ssltest/ (ожидается оценка A или выше).
- Подключить внешний мониторинг доступности адреса `https://reduction.uz/healthz/`
  (ответ `ok`; `503` означает недоступность базы данных).

## 6. Резервное копирование

`deploy/scripts/backup.sh` сохраняет выгрузку базы (`pg_dump -Fc`) и архив
загруженных файлов, проверяет их читаемость и удаляет локальные копии старше
14 дней. Ежедневный запуск через cron (`crontab -e`):

```cron
15 3 * * * cd /opt/reduction && BACKUP_DIR=/var/backups/reduction ./deploy/scripts/backup.sh >> /var/log/reduction-backup.log 2>&1
```

Рекомендации:

- хранить копии **вне VPS** (`BACKUP_RCLONE_REMOTE`, хранилище с S3-совместимым API
  или другой сервер) — копия на том же сервере не спасёт при его потере;
- шифровать копии, которые уходят за пределы сервера (`BACKUP_AGE_RECIPIENT`);
  закрытый ключ хранить отдельно от сервера;
- не реже раза в квартал проверять восстановление на отдельном сервере.

Восстановление (база и, при необходимости, файлы будут **заменены**;
скрипт попросит подтвердить имя базы):

```bash
./deploy/scripts/restore.sh /var/backups/reduction/db-<дата>.dump /var/backups/reduction/media-<дата>.tar.gz
```

## 7. Обновление сайта

```bash
cd /opt/reduction
./deploy/scripts/backup.sh                  # копия перед обновлением
git pull
docker compose build --pull
docker compose up -d                        # миграции применяются при старте web
docker compose ps && docker image prune -f
```

Откат: вернуть предыдущий коммит (`git checkout <коммит>`), пересобрать
и перезапустить. Если новая версия меняла структуру базы — восстановить копию,
сделанную перед обновлением.

### Обновление PostgreSQL до новой мажорной версии

Только через выгрузку и загрузку: `backup.sh` → остановить сервисы → сменить
образ в `docker-compose.yml` → удалить том `pgdata` (после проверки копии!) →
`docker compose up -d db` → `restore.sh`.

## 8. Эксплуатация

| Задача | Команда |
|---|---|
| Состояние сервисов | `docker compose ps` |
| Журналы приложения | `docker compose logs -f web` |
| Журналы Nginx | `docker compose logs -f nginx` |
| Перезапуск | `docker compose restart web` |
| Консоль Django | `docker compose exec web python manage.py shell` |
| Разблокировать вход после неудачных попыток | `docker compose exec web python manage.py axes_reset` |
| Место на диске | `df -h && docker system df` |

Журналы контейнеров ротируются (5 файлов по 10 МБ на сервис).

Дополнительно вход в CMS можно ограничить IP-адресами фонда: см. закомментированный
блок `location /admin/` в `deploy/nginx/reduction.conf`.

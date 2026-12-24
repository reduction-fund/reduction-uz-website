# Развёртывание на VPS

Публикация сайта и изменение DNS выполняются только после согласования с фондом.

## 1. Требования к серверу

| Параметр | Минимум | Рекомендуется | Сервер фонда |
|---|---|---|---|
| CPU | 2 vCPU | 2–4 vCPU | 4 ядра |
| Память | 2 ГБ | 4 ГБ | 8 ГБ |
| Диск | 30 ГБ SSD | 60 ГБ SSD (рост медиафайлов и копий) | 120 ГБ NVMe |
| ОС | Ubuntu 24.04 LTS или Debian 13 | Ubuntu 26.04 LTS | Ubuntu 26.04 LTS |
| Сеть | Публичный IPv4, открытые порты 80 и 443 | | TAS-IX 200 Мбит/с, интернет 30 Мбит/с |

Сервера фонда хватает с запасом для сайта и Telegram-бота: в работе все
контейнеры вместе занимают порядка 1–1,5 ГБ памяти. Посетители из Узбекистана
идут через TAS-IX. Боту нужен выход в интернет к `api.telegram.org` (исходящий
HTTPS; входящие порты для бота не нужны, он сам опрашивает Telegram).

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
> наружу публикуются только 80 и 443 (Nginx), порт 8443 — только на `127.0.0.1`; база данных и приложение
> во внешнюю сеть не выходят.

Docker Engine и плагин Compose — из официального репозитория Docker:
https://docs.docker.com/engine/install/ubuntu/ (перед установкой убедитесь,
что ваша версия Ubuntu есть в списке поддерживаемых на этой странице).
Пакет `docker.io` из репозитория Ubuntu тоже подойдёт, если в нём есть
плагин Compose v2 (`docker compose version`).

Часовой пояс сервера на работу сайта не влияет (приложение хранит время в UTC
и показывает по Ташкенту), но для удобства чтения журналов:
`sudo timedatectl set-timezone Asia/Tashkent`.

## 3. Установка

```bash
sudo mkdir -p /opt/reduction-uz && sudo chown "$USER" /opt/reduction-uz
git clone https://github.com/reduction-fund/reduction-uz-website.git /opt/reduction-uz
cd /opt/reduction-uz
cp .env.example .env && chmod 600 .env
nano .env        # DJANGO_SECRET_KEY, DJANGO_ADMIN_PATH, POSTGRES_PASSWORD, ANTIKOR_ENCRYPTION_KEY и прочее, см. ENVIRONMENT_VARIABLES.md
```

Сборка и запуск приложения (Nginx пока не запускается — нет сертификата):

```bash
docker compose build --pull
docker compose up -d db web scheduler bot
docker compose ps                     # web должен стать healthy
docker compose exec web python manage.py bootstrap_site --hostname reduction.uz --port 443
docker compose exec web python manage.py setup_roles
docker compose exec web python manage.py createsuperuser
```

`bootstrap_site` создаёт структуру сайта на 4 языках: 7 разделов и 37 подразделов
по карте сайта (пустые страницы-заготовки), быстрые ссылки на главной.
Команду можно запускать повторно: существующие страницы она не трогает.

Сервис `bot` (Telegram-бот «Антикоррупция») стартует вместе с сайтом и ждёт,
пока в админке не будет указан токен: **Настройки → Telegram-бот (антикоррупция)**. После
сохранения токена бот подключается сам примерно за 30 секунд, перезапуск не нужен.
Порядок настройки — [TELEGRAM_BOT.md](TELEGRAM_BOT.md).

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

- Войти в CMS `https://reduction.uz/<DJANGO_ADMIN_PATH>/` (адрес — в `.env` на сервере,
  `grep DJANGO_ADMIN_PATH .env`), настроить 2FA (приложение-аутентификатор).
- Заполнить «Настройки → Сведения о Фонде» на всех языках (после подтверждения данных).
- Проверить SSL: https://www.ssllabs.com/ssltest/ (ожидается оценка A или выше).
- Подключить внешний мониторинг доступности адреса `https://reduction.uz/healthz/`
  (ответ `ok`; `503` означает недоступность базы данных).

## 6. Резервное копирование

`deploy/scripts/backup.sh` сохраняет выгрузку базы (`pg_dump -Fc`) и архив
загруженных файлов, проверяет их читаемость и удаляет локальные копии старше
14 дней. Ежедневный запуск через cron (`crontab -e`):

```cron
15 3 * * * cd /opt/reduction-uz && BACKUP_DIR=/var/backups/reduction ./deploy/scripts/backup.sh >> /var/log/reduction-backup.log 2>&1
```

**Настройки резервного копирования в одном месте — `/etc/reduction-backup.env`.**
Переменные `BACKUP_DIR`, `BACKUP_KEEP_DAYS`, `BACKUP_AGE_RECIPIENT`, `BACKUP_RCLONE_REMOTE`,
заданные в строке cron, в `crontab` или в окружении оболочки, **не видны** резервной копии,
которую делает автоматическое развёртывание (раздел 7), и ручному `sudo …` (sudo очищает
окружение). Чтобы все копии делались с одинаковыми настройками, храните их в файле
`/etc/reduction-backup.env` (владелец root, права `0600`), например:

```bash
# /etc/reduction-backup.env — только эти четыре ключа, по одному на строку
BACKUP_DIR=/var/backups/reduction
BACKUP_KEEP_DAYS=14
# BACKUP_AGE_RECIPIENT="age1…"           # шифрование: открытый ключ age
# BACKUP_RCLONE_REMOTE=remote:bucket/path # копия во внешнее хранилище rclone
```

Формат строгий (сценарий развёртывания файл **не исполняет**, а разбирает и проверяет):
пустые строки, комментарии с `#` в начале строки и строки `[export ]КЛЮЧ=значение`;
значение — без кавычек или целиком в `"…"`/`'…'`, без `$`, `` ` ``, `\`, `;` и комментариев
в конце строки; ключ с пробелом в значении (`ssh-ed25519 …`) — только в кавычках; `BACKUP_DIR` —
абсолютный путь вне `/opt/reduction-uz`. Ключ, которого нет в файле (или нет самого файла), —
значение по умолчанию сценария копирования (`/var/backups/reduction`, 14 дней,
без шифрования и без внешнего хранилища). Тот же файл подключайте в cron
(`/etc/cron.d/reduction-backup`):

```cron
15 3 * * * root /bin/sh -c 'set -a; . /etc/reduction-backup.env; set +a; exec /usr/local/sbin/reduction-backup' >> /var/log/reduction-backup.log 2>&1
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

### Автоматическое развёртывание (GitHub Actions)

После успешного CI на push в `main` workflow `.github/workflows/deploy.yml` подключается
к серверу по SSH и выполняет одну команду — `sudo -n /usr/local/sbin/reduction-deploy <SHA>`,
где SHA — коммит, прошедший CI. Ручной запуск (Actions → «Развёртывание (production)»)
передаёт текущий SHA ветки `main`.

Сценарий `deploy/server/reduction-deploy` разворачивает **строго переданный коммит**
(fast-forward, не `git pull`) и до любых изменений проверяет:

- аргумент — ровно 40 символов `0-9a-f`;
- не идёт другое развёртывание (`flock`, иначе код 75);
- рабочая копия `/opt/reduction-uz` целиком (включая `.git` и `.env`) и все каталоги над ней
  принадлежат root и недоступны для записи группе и остальным; в `.env` нет переменных
  `COMPOSE_*`/`DOCKER_*`;
- `/usr/local/sbin/reduction-backup` и каталоги над ним принадлежат root и недоступны
  для записи другим;
- если есть `/etc/reduction-backup.env` — он (и каталоги над ним) принадлежит root, недоступен
  для записи другим и содержит только допустимые строки (раздел 6);
- рабочая копия чистая и стоит на ветке `main`;
- после `git fetch` с `https://github.com/reduction-fund/reduction-uz-website.git` переданный
  коммит — вершина `origin/main` (иначе код 65: в `main` пришёл новый коммит);
- в GitHub для коммита есть успешный прогон CI на push в `main` (иначе код 66).

Затем: резервная копия (`/usr/local/sbin/reduction-backup` с настройками из
`/etc/reduction-backup.env`; её вывод пишется только в `/var/log/reduction-backup.log`
на сервере — журнал GitHub Actions публичного репозитория виден всем, поэтому в нём лишь
отмечено, какие ключи заданы, без значений), переход на коммит, сборка образа,
`check --deploy` в новом образе и `nginx -t` новой конфигурации во временном контейнере.
Ошибка на этих шагах возвращает рабочую копию и образ к прежней версии — работающие
контейнеры не затрагиваются. После этого `docker compose up -d`, ожидание готовности `web`,
перезапуск Nginx, если менялась его конфигурация, проверка, что все сервисы запущены,
и `check --deploy` в контейнере.

**Если новая версия не заработала**, сценарий сам возвращает прежнюю: рабочую копию, образ
и контейнеры, затем ждёт, пока сайт снова будет готов. Развёртывание в GitHub при этом красное:

| Код | Что это значит | Что делать |
|---|---|---|
| 70 | Прежняя версия возвращена, сайт работает | Исправить новую версию в `main` |
| 71 | Вернуть прежнюю версию не удалось, сайт может не работать | Раздел «Откат» ниже |
| 1 | Ошибка до запуска новой версии, сайт не затронут | Прочитать журнал развёртывания |

- Журнал шагов и журналы контейнеров неудачной версии — на сервере, `/var/log/reduction-deploy.log`
  (читает только root). В журнал GitHub журналы контейнеров не попадают: он виден всем.
- **База данных не возвращается**: за это время могли прийти новые обращения. Поэтому миграции
  должны быть совместимы с прежней версией: новые таблицы и поля добавляются сразу, а ненужные
  удаляются только в следующем обновлении.
- Если `web` не готов примерно за две минуты, запуск считается неудачным. Долгую миграцию
  выполняйте вручную, предупредив о перерыве.
- Обрыв связи между GitHub и сервером развёртывание не прерывает: итог будет в журнале на сервере.

**Почему всё должно принадлежать root.** Сценарий работает от root, а `docker compose` читает
из `/opt/reduction-uz` `docker-compose.yml`, `Dockerfile`, `.env` и монтирует `deploy/nginx`.
Если хоть что-то из этого может менять другой пользователь, он может получить root
(например, описать в compose-файле контейнер с корнем сервера). Проверка «рабочая копия
чистая» от этого не защищает: владелец `.git` может скрыть правку от `git status`
или изменить файл между проверкой и сборкой. Поэтому сценарий не запускает файлы из рабочей
копии (резервную копию делает отдельный `/usr/local/sbin/reduction-backup`) и отказывается
работать, если рабочая копия или сценарий резервного копирования доступны на запись
не только root.

**Требования к `/usr/local/sbin/reduction-backup`** (устанавливается на сервере отдельно,
в репозитории его нет): принадлежит root, права `0755` или строже; работает без аргументов
и без ввода; возвращает 0, только если копия создана; работает с минимальным окружением
(`PATH`, `LC_ALL`, `HOME=/root` и ключи `BACKUP_*` из `/etc/reduction-backup.env`, если файл
есть — других переменных, в том числе из crontab, нет), текущий каталог — `/opt/reduction-uz`; не использует
блокировку `/run/reduction-deploy.lock` (её держит развёртывание) и не запускает файлы
из каталога, доступного на запись не только root.

Сценарий устанавливается **копией** с владельцем root — из рабочей копии он не запускается.
Правило sudoers (`deploy/server/reduction-deploy.sudoers`) разрешает пользователю
развёртывания только этот вызов с одним аргументом-SHA.

Если `/opt/reduction-uz` сейчас принадлежит другому пользователю, замените его чистой копией
от root на том же коммите. Контейнеры продолжают работать: база, media и сертификаты лежат
в томах Docker (`reduction_pgdata`, `reduction_media`, `reduction_certbot-*`), которые от пути
каталога не зависят; из каталога смонтирована только конфигурация Nginx. `.env` переносится.
Команды — в одной сессии root (`sudo -i`):

```bash
OWNER="$(stat -c %U /opt/reduction-uz/.git)"; ORIG="$(stat -c '%U:%G %a' /opt/reduction-uz)"; echo "$OWNER / $ORIG"
CUR="$(sudo -u "$OWNER" git -C /opt/reduction-uz rev-parse HEAD)"; echo "$CUR"
sudo -u "$OWNER" git -C /opt/reduction-uz status --porcelain                 # должно быть пусто
sudo -u "$OWNER" git -C /opt/reduction-uz status --porcelain --ignored       # что не в Git (см. ниже)
grep -nE '^[[:space:]]*(export[[:space:]]+)?(COMPOSE_|DOCKER_)' /opt/reduction-uz/.env   # должно быть пусто
git clone --quiet https://github.com/reduction-fund/reduction-uz-website.git /opt/reduction-uz.new
git -C /opt/reduction-uz.new reset --quiet --hard "$CUR"
install -o root -g root -m 0600 /opt/reduction-uz/.env /opt/reduction-uz.new/.env
chown -R root:root /opt/reduction-uz.new && chmod -R go-w /opt/reduction-uz.new
diff -rq -x .git /opt/reduction-uz /opt/reduction-uz.new    # только служебные файлы вроде __pycache__
mv /opt/reduction-uz /opt/reduction-uz.old && mv /opt/reduction-uz.new /opt/reduction-uz
chown root:root /opt/reduction-uz.old && chmod 700 /opt/reduction-uz.old   # копия .env в .old — только для root
cd /opt/reduction-uz && docker compose restart nginx        # смонтировать конфигурацию из нового каталога
```

`git status --ignored` и `diff` покажут файлы, которых нет в Git. Кроме `.env` и служебных
(`__pycache__`, `.pytest_cache`) их быть не должно; особенно — `docker-compose.override.yml`
(docker compose подключает его сам) и других `.env.*`: если есть, сначала разберитесь,
нужны ли они. Возврат: `mv /opt/reduction-uz /opt/reduction-uz.new && mv /opt/reduction-uz.old
/opt/reduction-uz`, вернуть владельца и права из `$ORIG` и `docker compose restart nginx`.

Установка или обновление сценария на сервере (`<коммит>` — коммит репозитория, из которого
берутся файлы; `<sha256>` — контрольная сумма файла из описания изменений):

```bash
# в сессии root (sudo -i); файлы — в /root, а не в /tmp, куда могут писать другие пользователи
curl -fsSL https://raw.githubusercontent.com/reduction-fund/reduction-uz-website/<коммит>/deploy/server/reduction-deploy -o /root/reduction-deploy.new
echo "<sha256>  /root/reduction-deploy.new" | sha256sum -c -
install -o root -g root -m 0755 /root/reduction-deploy.new /usr/local/sbin/reduction-deploy
```

Правило sudoers (`deploy` — пользователь из секрета `DEPLOY_USER`; `<sha256 sudoers>` —
контрольная сумма шаблона из описания изменений):

```bash
curl -fsSL https://raw.githubusercontent.com/reduction-fund/reduction-uz-website/<коммит>/deploy/server/reduction-deploy.sudoers -o /root/reduction-deploy.sudoers.src
echo "<sha256 sudoers>  /root/reduction-deploy.sudoers.src" | sha256sum -c -
sed 's/^DEPLOY_USER_NAME /deploy /' /root/reduction-deploy.sudoers.src > /root/reduction-deploy.sudoers
visudo -cf /root/reduction-deploy.sudoers
install -o root -g root -m 0440 /root/reduction-deploy.sudoers /etc/sudoers.d/reduction-deploy
grep -rn reduction-deploy /etc/sudoers /etc/sudoers.d/   # других правил для сценария быть не должно
```

Безопасная проверка (ничего не меняет: такого коммита нет, сценарий завершится с кодом 65):

```bash
sudo -u deploy sudo -n /usr/local/sbin/reduction-deploy 0000000000000000000000000000000000000000; echo "код $?"
```

Пользователь развёртывания не должен состоять в группе `docker` и иметь права записи
в `/opt/reduction-uz`: иначе SSH-ключ из GitHub даёт больше, чем развёртывание проверенного
коммита.

**Ограничение SSH-ключа GitHub на сервере.** Ключ из секрета `DEPLOY_SSH_KEY` должен позволять
только развёртывание — без оболочки, пересылки портов и других команд. Для этого в
`authorized_keys` пользователя развёртывания ему задаётся принудительная команда
`deploy/server/reduction-deploy-ssh`: она пропускает лишь строку
`sudo -n /usr/local/sbin/reduction-deploy <40 символов 0-9a-f>` (ровно такую отправляет workflow),
остальное отклоняет с кодом 77 и записью в журнал (`journalctl -t reduction-deploy-ssh`).
Другие ключи этого пользователя ограничение не затрагивает. В сессии root:

```bash
curl -fsSL https://raw.githubusercontent.com/reduction-fund/reduction-uz-website/<коммит>/deploy/server/reduction-deploy-ssh -o /root/reduction-deploy-ssh.new
echo "<sha256>  /root/reduction-deploy-ssh.new" | sha256sum -c -
install -o root -g root -m 0755 /root/reduction-deploy-ssh.new /usr/local/sbin/reduction-deploy-ssh
```

Затем в `~deploy/.ssh/authorized_keys` в начало строки с ключом GitHub Actions (его открытая
часть: `ssh-keygen -y -f <файл ключа>` там, где ключ создавался) допишите параметры:

```
restrict,command="/usr/local/sbin/reduction-deploy-ssh" ssh-ed25519 AAAA… github-actions-reduction-deploy
```

**Секреты — в окружении `production`.** Задание развёртывания работает в окружении
`production` (`environment: production` в `deploy.yml`). Секреты `DEPLOY_*` храните в нём,
а не на уровне репозитория: тогда workflow из любой другой ветки их не получит, даже если
её запушит участник с правом записи. Settings → Environments → `production`:
Deployment branches and tags → Selected branches and tags → `main`; Environment secrets —
`DEPLOY_SSH_KEY`, `DEPLOY_KNOWN_HOSTS`, `DEPLOY_HOST`, `DEPLOY_USER`. После этого удалите
одноимённые секреты в Settings → Secrets and variables → Actions → Repository secrets.
Обязательных согласующих (Required reviewers) не задавайте, иначе развёртывание будет
ждать ручного подтверждения.

**Адрес сервера в секретах.** В `DEPLOY_HOST` задайте IP-адрес сервера, а не домен, и такой же адрес —
в начале строки `DEPLOY_KNOWN_HOSTS`. Тогда развёртывание не зависит от того, куда ведёт домен.
Строку можно получить на самом сервере (это открытая часть ключа, не секрет):

```bash
awk '{print "<IP сервера>", $1, $2}' /etc/ssh/ssh_host_ed25519_key.pub
```

**Ветка `main`.** Settings → Rules → Rulesets → New branch ruleset: цель — ветка по умолчанию,
Enforcement — Active, правила Restrict deletions и Block force pushes. Без них
пользователь с правом записи может перезаписать или удалить историю `main`.

### Обновление вручную на сервере

Предпочтительно — тем же сценарием, с SHA текущего `main` (его CI должен быть успешным):

```bash
sudo /usr/local/sbin/reduction-deploy "$(git ls-remote https://github.com/reduction-fund/reduction-uz-website.git refs/heads/main | cut -f1)"
```

Или по шагам (рабочая копия принадлежит root, поэтому всё — через `sudo`):

```bash
cd /opt/reduction-uz
sudo sh -c 'set -a; . /etc/reduction-backup.env; set +a; exec /usr/local/sbin/reduction-backup'   # копия перед обновлением
sudo git pull --ff-only
sudo docker compose build --pull
sudo docker compose up -d                        # миграции применяются при старте web
sudo docker compose ps && sudo docker image prune -f
```

После обновления, в котором появились новые разделы или роли (например,
видеоблог), один раз выполните — существующие страницы и права не меняются,
добавляется только недостающее:

```bash
docker compose exec web python manage.py bootstrap_site --hostname reduction.uz --port 443
docker compose exec web python manage.py setup_roles
```

### Сверка опубликованных файлов

```bash
docker compose exec web python manage.py check_published_files
```

Команда ничего не исправляет и не удаляет: дополняет реестр опубликованных файлов и сравнивает
контрольные суммы. Код завершения 0 — всё совпало, 1 — есть расхождения. Что значит сообщение:

| Сообщение | Причина и действие |
| --- | --- |
| `Все опубликованные файлы без изменений: N` | Всё в порядке |
| `содержимое файла изменено` | Файл на диске переписан не через CMS. Не публикуйте ничего поверх, сравните с резервной копией и проверьте доступ к серверу |
| `в базе указан другой файл` | Запись изменена прямо в базе. Действия те же |
| `файл отсутствует или не читается`, `файл не читается` | Файл пропал или повреждён диск. Восстановите его из резервной копии |
| `запись удалена в обход CMS` | Запись удалена прямо в базе. Восстановите из резервной копии |

Реестр фиксирует файлы такими, какими они были при первом запуске этой версии. Проверяются
исходные файлы; уменьшенные копии изображений создаются из них заново при необходимости.

Если меняли `deploy/nginx/reduction.conf`, перезапустите Nginx:
`docker compose restart nginx`.

Видео занимают много места: следите за свободным местом на диске (`df -h`)
и размером копий — архив медиафайлов в `backup.sh` включает видео, и каждая
ежедневная копия хранится 14 дней. При большом объёме видео храните копии
вне сервера (`BACKUP_RCLONE_REMOTE`) или сократите срок хранения.

Если сайт уже наполнялся на узбекской латинице в старом написании
(Oʻ, Gʻ, Sh, Ch), один раз после обновления переведите текст на новые буквы
(Ö, Ğ, Ş, Ç). Сначала посмотрите, что изменится, затем примените:

```bash
docker compose exec web python manage.py convert_uz_latin --dry-run
docker compose exec web python manage.py convert_uz_latin
```

Команда меняет только узбекскую латиницу (страницы, их последние версии
и справочники), адреса страниц и обращения в бот не трогает. Повторный
запуск ничего не меняет.

### Откат

При сбое развёртывания прежняя версия возвращается сама (раздел «Автоматическое развёртывание»).
Команды ниже нужны, если это не удалось (код 71) или ошибка обнаружилась позже.

Прежний коммит указан в журнале развёртывания («развёрнут … (был …)», а также
`journalctl -t reduction-deploy`); образ прежней версии сохраняется как `reduction-web:previous`:

```bash
cd /opt/reduction-uz
sudo git reset --keep <прежний SHA>                     # ветка main остаётся, история не теряется
sudo docker image tag reduction-web:previous reduction-web:latest
sudo docker compose up -d
sudo docker compose restart nginx                       # подхватить прежнюю конфигурацию Nginx
```

Если новая версия только добавила таблицы или поля, базу восстанавливать не нужно: прежняя версия
их не замечает. Копию, сделанную перед обновлением (`deploy/scripts/restore.sh`, раздел 6),
восстанавливайте, только если прежняя версия с новой базой не работает: обращения и правки,
появившиеся после копии, при этом пропадут. Следующее автоматическое развёртывание
снова переведёт сервер на вершину `main` — исправление нужно сначала внести в `main`.

### Обновление PostgreSQL до новой мажорной версии

Только через выгрузку и загрузку: `backup.sh` → остановить сервисы → сменить
образ в `docker-compose.yml` → удалить том `pgdata` (после проверки копии!) →
`docker compose up -d db` → `restore.sh`.

## 8. Эксплуатация

| Задача | Команда |
|---|---|
| Состояние сервисов | `docker compose ps` |
| Журналы приложения | `docker compose logs -f web` |
| Журналы Telegram-бота | `docker compose logs -f bot` |
| Перезапуск бота | `docker compose restart bot` |
| Журналы Nginx | `docker compose logs -f nginx` |
| Перезапуск | `docker compose restart web` |
| Консоль Django | `docker compose exec web python manage.py shell` |
| Проверить, не изменены ли опубликованные файлы в обход CMS | `docker compose exec web python manage.py check_published_files` |
| Разблокировать вход после неудачных попыток | `docker compose exec web python manage.py axes_reset` |
| Место на диске | `df -h && docker system df` |

Журналы контейнеров ротируются (5 файлов по 10 МБ на сервис).

Адрес CMS задаётся переменной `DJANGO_ADMIN_PATH` (случайная строка, например
`openssl rand -hex 12`), по `/admin/` сайт отвечает 404. Чтобы сменить адрес:

```bash
cd /opt/reduction-uz
nano .env                                   # DJANGO_ADMIN_PATH=<новое значение>
docker compose up -d web bot                # пересоздать контейнеры с новым .env
```

Nginx править не нужно: ограничения для входа и загрузки видео в его конфигурации
действуют при любом адресе админки. Закрыть админку из интернета
совсем — следующий раздел.

### Закрытый вход в админку

Nginx слушает второй порт, 8443. Он опубликован только на `127.0.0.1` сервера, поэтому открыть его
можно лишь через SSH. При `ADMIN_TUNNEL_ONLY=true` админка работает только через этот порт, а из
интернета её адрес отвечает так же, как любая несуществующая страница. Публичный сайт, пароль,
код из приложения (2FA), обычный вход по SSH и развёртывание из GitHub не меняются.

**Настройка на компьютере с Windows (один раз)**

1. Сохраните `deploy/windows/admin.cmd` и откройте его в Блокноте.
2. Впишите адрес админки в строку `ADMIN_PATH` и IP-адрес сервера из кабинета хостинга в строку
   `SERVER_IP`. Имя `reduction.uz` вместо IP не подходит: если домен будет вести на внешнюю защиту,
   SSH по имени работать перестанет.
3. Заполненный файл храните только на своём компьютере.

**Запуск.** Дважды щёлкните файл или запустите его в PowerShell: `.\admin.cmd`. Установится
SSH-соединение, и админка откроется в отдельном окне Edge. Адрес в строке браузера прежний,
`https://reduction.uz/…`. Чтобы закончить, закройте чёрное окно.

Сервер проверяется по ключу, который компьютер запомнил при первом подключении к `reduction.uz`.
Если SSH сообщает, что ключ изменился (`REMOTE HOST IDENTIFICATION HAS CHANGED`), не продолжайте:
сначала сверьте отпечаток в консоли сервера в кабинете хостинга.

**Включение ограничения** — только после успешного входа через этот файл:

```bash
cd /opt/reduction-uz
sudo nano .env                              # ADMIN_TUNNEL_ONLY=true
sudo docker compose up -d web
```

**Проверка после включения**

| Что сделать | Должно быть |
|---|---|
| Открыть адрес админки в обычном браузере | «Страница не найдена» |
| Открыть админку через `admin.cmd` | Вход: пароль и код из приложения |
| Подключиться по SSH: `ssh deploy@<IP сервера>` | Работает как раньше |
| Actions → «Развёртывание (production)» → Run workflow | Завершается успешно |

**Если вход не работает**

| Что случилось | Что сделать |
|---|---|
| Чёрное окно закрывается или пишет `Permission denied` | Проверить SSH отдельно: `ssh deploy@<IP сервера>`. Без него админка не откроется |
| `Address already in use` | Порт занят на компьютере: закрыть старое чёрное окно или сменить `LOCAL_PORT` в файле |
| Страница открылась с ошибкой соединения | На сервере: `sudo docker compose ps nginx` и `sudo ss -ltn \| grep 8443` |
| Админка не открывается даже через файл | Вернуть прежний вход: в `.env` поставить `ADMIN_TUNNEL_ONLY=false` и выполнить `sudo docker compose up -d web` |
| Компьютер или ключ утерян | Войти через консоль сервера в кабинете хостинга, удалить старый ключ из `~deploy/.ssh/authorized_keys`, добавить новый. До этого можно временно вернуть `ADMIN_TUNNEL_ONLY=false` |

Консоль сервера проверьте заранее, пока всё работает: это единственный вход, которому не нужен SSH-ключ.

### Работа за Cloudflare (подготовлено, выключено)

Сейчас сайт работает без Cloudflare, и этот раздел ничего не включает. DNS, почту и firewall
сценарий `deploy/scripts/cloudflare.sh` не меняет, порт 80, вход через SSH и продление сертификата
сайта не затрагивает.

| Режим | Адрес посетителя | Прямой доступ к серверу |
|---|---|---|
| Выключено (сейчас) | адрес соединения | открыт |
| `trust` | от Cloudflare, если предъявлен сертификат нашей зоны | открыт |
| `lock` | то же | закрыт: соединение обрывается без ответа |

**До подключения.** Вход в админку через `admin.cmd` и развёртывание из GitHub должны работать по
IP-адресу сервера, а не по имени `reduction.uz` (см. «Закрытый вход в админку» и «Адрес сервера
в секретах»).

**Порядок включения.** Каждый шаг — после проверки предыдущего.

1. Подключить домен к Cloudflare и выбрать режим шифрования **Full (strict)**. На сервере остаётся
   сертификат Let's Encrypt. Режимы Off, Flexible и Full не подходят.
2. Выпустить сертификат нашей зоны:

   ```bash
   cd /opt/reduction-uz
   sudo deploy/scripts/cloudflare.sh prepare
   ```

   Его центр сертификации создаётся один раз, выпускает один сертификат, и ключ центра тут же удаляется.
3. Загрузить сертификат в Cloudflare: SSL/TLS → Origin Server → Authenticated Origin Pulls →
   **Zone-level**. Общий сертификат (Global) не подходит: он одинаков у всех клиентов Cloudflare.
   После загрузки удалить каталог с ключом — команду напечатает `prepare`.
4. Учитывать адрес посетителя и убедиться, что запросы идут через зону:

   ```bash
   sudo deploy/scripts/cloudflare.sh trust
   sudo deploy/scripts/cloudflare.sh status
   ```

   Если «через Cloudflare — 0», хотя сайт открыт, в Cloudflare включён не тот сертификат. Сайт при этом
   работает, но адреса посетителей не различаются.
5. Через несколько дней, когда прямых запросов почти не останется, закрыть прямой доступ:

   ```bash
   sudo deploy/scripts/cloudflare.sh lock
   ```

   Если через Cloudflare за последние 10 минут не пришло ни одного запроса, команда откажется.

**Настройки Cloudflare, которые нельзя менять**

| Настройка | Значение | Почему |
|---|---|---|
| Browser Cache TTL | Respect Existing Headers | Иначе браузеры сохранят то, что сайт хранить запретил |
| Правила «Cache Everything», Edge Cache TTL | не создавать | Они важнее заголовков сайта и сохранили бы закрытые документы |
| Always Online | выключено | Показывает копии снятых с публикации страниц |
| Pseudo IPv4: Overwrite Headers; Remove visitor IP headers | выключено | Искажают адрес посетителя |
| Проверки и блокировки для `/.well-known/acme-challenge/` | не применять | Иначе не продлится сертификат сайта |

**Что хранит кеш**

| Что | Браузер | Nginx | Cloudflare |
|---|---|---|---|
| Админка, документы, закрытые разделы, вошедшие сотрудники | нет | нет | нет |
| Поиск, ошибки, перенаправления | переспрашивает | нет | нет |
| Публичные страницы | переспрашивает | 10 с | нет |
| Изображения | 30 дней | нет | 10 минут |
| Видео | 30 дней | нет | нет |
| Стили, скрипты, шрифты | год (имя меняется вместе с файлом) | нет | по заголовку |

Удалённое изображение исчезает из Cloudflare за 10 минут; сразу — Caching → Purge Cache. В браузере тех,
кто его уже видел, копия может оставаться до 30 дней.

**Откат**

| Что случилось | Что сделать |
|---|---|
| Сайт не открывается после `lock` | `sudo deploy/scripts/cloudflare.sh unlock` |
| Ошибка 400 или неверные адреса в журнале после `trust` | `sudo deploy/scripts/cloudflare.sh off` |
| Отключаем Cloudflare (DNS only, возврат NS) | **Сначала** `off` на сервере и только потом DNS: при включённом `lock` сайт напрямую не откроется |

Команды безопасно повторять. Они действуют на работающий Nginx без перезапуска; если новая конфигурация
не проходит проверку, остаётся прежняя.

**Сроки.** Сертификат зоны действует 5 лет, за 60 дней до конца предупредит `status`. Замена: `off`,
`prepare`, загрузка в Cloudflare, `trust`, `lock`. Сертификат сайта продлевает `certbot`, как и раньше.

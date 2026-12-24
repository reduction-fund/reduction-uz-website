#!/usr/bin/env bash
# Работа сервера за Cloudflare: доверие к адресу посетителя и закрытие прямого доступа.
#
#   sudo deploy/scripts/cloudflare.sh status    что сейчас включено
#   sudo deploy/scripts/cloudflare.sh prepare   выпустить сертификат зоны для Cloudflare
#   sudo deploy/scripts/cloudflare.sh trust     доверять адресу посетителя от нашей зоны
#   sudo deploy/scripts/cloudflare.sh lock      принимать HTTPS только от нашей зоны
#   sudo deploy/scripts/cloudflare.sh unlock    снова принимать всех
#   sudo deploy/scripts/cloudflare.sh off       выключить всё, как до Cloudflare
#
# По умолчанию всё выключено. Вход в админку через SSH, порт 80 и продление сертификата Let's Encrypt
# сценарий не затрагивает, DNS и firewall не меняет. Новая конфигурация сначала проверяется;
# при ошибке возвращается прежняя, работающий Nginx не останавливается.
set -euo pipefail
umask 022

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
# Другие значения нужны только тестам.
folder="${CLOUDFLARE_DIR:-$root/deploy/nginx/cloudflare}"
issued="${CLOUDFLARE_ISSUED_DIR:-/root/cloudflare-zone-certificate}"
templates="$root/deploy/nginx/cloudflare"

die() { echo "ОШИБКА: $*" >&2; exit 1; }

find_nginx() {
    container="${NGINX_CONTAINER:-$(docker compose --project-directory "$root" ps -q nginx)}"
    if [ -z "$container" ] || ! docker inspect "$container" >/dev/null; then die "Nginx не запущен"; fi
}

enabled() { [ -f "$folder/$1" ]; }

# Записать или убрать файлы и применить; при любой ошибке вернуть всё как было.
apply() {
    local change="$1" backup name
    backup="$(mktemp -d)"
    for name in trust.conf lock.conf http/names.conf; do
        if enabled "$name"; then install -D -m 0644 "$folder/$name" "$backup/$name"; fi
    done
    "$change"
    if docker exec "$container" nginx -t -q && docker exec "$container" nginx -s reload 2>/dev/null; then
        rm -rf "$backup"
        sleep 1 # прежние процессы Nginx успевают передать приём соединений новым
        return 0
    fi
    for name in trust.conf lock.conf http/names.conf; do
        rm -f "$folder/$name"
        if [ -f "$backup/$name" ]; then install -D -m 0644 "$backup/$name" "$folder/$name"; fi
    done
    rm -rf "$backup"
    die "новая конфигурация не прошла проверку, возвращена прежняя"
}

enable_file() { install -D -m 0644 "$templates/$1.example" "$folder/$1"; }
add_trust() { enable_file trust.conf; }
add_lock() { enable_file lock.conf; enable_file http/names.conf; }
drop_lock() { rm -f "$folder/lock.conf" "$folder/http/names.conf"; }
drop_all() { drop_lock; rm -f "$folder/trust.conf"; }

# Сколько запросов за последние 10 минут пришло таким путём (последнее слово строки журнала).
visits() { docker logs --since 10m "$container" 2>/dev/null | grep -c " $1\$" || true; }

# Сертификат центра зоны: есть, не просрочен и это не общий сертификат Cloudflare.
check_authority() {
    local pem="$folder/zone-ca.pem"
    [ -s "$pem" ] || die "нет $pem — сначала выполните prepare"
    openssl x509 -in "$pem" -noout -checkend 86400 >/dev/null || die "сертификат зоны просрочен — выполните prepare заново"
    [ "$(grep -c 'BEGIN CERTIFICATE' "$pem")" = 1 ] || die "в $pem должен быть ровно один сертификат"
    if [[ "$(openssl x509 -in "$pem" -noout -subject -issuer)" =~ [Cc]loud[Ff]lare ]]; then
        die "в $pem общий сертификат Cloudflare: он одинаков у всех её клиентов и нашу зону не подтверждает"
    fi
}

case "${1:-}" in
    status)
        if enabled trust.conf; then echo "Адрес посетителя от нашей зоны: учитывается"; else echo "Адрес посетителя от нашей зоны: не учитывается"; fi
        if enabled lock.conf; then echo "HTTPS: только через нашу зону Cloudflare"; else echo "HTTPS: открыт для всех"; fi
        if [ -s "$folder/zone-ca.pem" ]; then
            echo "Сертификат зоны действует до: $(openssl x509 -in "$folder/zone-ca.pem" -noout -enddate | cut -d= -f2)"
            openssl x509 -in "$folder/zone-ca.pem" -noout -checkend $((60 * 86400)) >/dev/null \
                || echo "ВНИМАНИЕ: осталось меньше 60 дней, выпустите новый (prepare)"
        else
            echo "Сертификат зоны: не выпущен"
        fi
        find_nginx
        echo "За 10 минут: через Cloudflare — $(visits cloudflare), прямо к серверу — $(visits direct), через SSH — $(visits ssh)"
        ;;
    prepare)
        enabled trust.conf && die "сертификат уже используется. Для замены сначала выполните off"
        [ ! -e "$issued" ] || die "$issued уже есть: сертификат выпущен, но не загружен? Уберите каталог, если он не нужен"
        work="$(mktemp -d)"
        trap 'rm -rf "$work"' EXIT
        # Свой центр выпускает ровно один сертификат, после чего его ключ удаляется: других таких не будет.
        openssl req -x509 -newkey rsa:2048 -nodes -sha256 -days 1826 -subj "/CN=reduction.uz origin CA $(date -u +%Y%m%d)" \
            -keyout "$work/ca.key" -out "$work/ca.pem" 2>/dev/null
        openssl req -newkey rsa:2048 -nodes -sha256 -subj "/CN=reduction.uz" \
            -keyout "$work/client.key" -out "$work/client.csr" 2>/dev/null
        printf 'basicConstraints=CA:FALSE\nkeyUsage=digitalSignature\nextendedKeyUsage=clientAuth\n' >"$work/ext"
        openssl x509 -req -sha256 -days 1825 -in "$work/client.csr" -CA "$work/ca.pem" -CAkey "$work/ca.key" \
            -set_serial "0x$(openssl rand -hex 16)" -extfile "$work/ext" -out "$work/client.pem" 2>/dev/null
        rm -f "$work/ca.key"
        openssl verify -purpose sslclient -CAfile "$work/ca.pem" "$work/client.pem" >/dev/null
        install -d -m 0700 "$issued"
        install -m 0600 "$work/client.pem" "$work/client.key" "$issued/"
        install -D -m 0644 "$work/ca.pem" "$folder/zone-ca.pem"
        echo "Готово. Загрузите в Cloudflare (SSL/TLS → Origin Server → Authenticated Origin Pulls → Zone-level):"
        echo "  сертификат: $issued/client.pem"
        echo "  ключ:       $issued/client.key — никому не пересылайте"
        echo "После загрузки удалите каталог: rm -r $issued"
        ;;
    trust)
        check_authority
        find_nginx
        apply add_trust
        echo "Включено: адрес посетителя принимается от нашей зоны Cloudflare. Прямой доступ пока открыт."
        ;;
    lock)
        check_authority
        enabled trust.conf || die "сначала выполните trust"
        find_nginx
        through="$(visits cloudflare)"
        [ "$through" -gt 0 ] || die "за 10 минут ни одного посещения через нашу зону Cloudflare: сайт закрылся бы для всех. Ничего не изменено"
        echo "За 10 минут: через Cloudflare — $through, прямо к серверу — $(visits direct) (такие запросы больше не пройдут)"
        apply add_lock
        echo "Включено: HTTPS принимается только от нашей зоны Cloudflare. Вернуть: $0 unlock"
        ;;
    unlock)
        find_nginx
        apply drop_lock
        echo "Прямой доступ снова открыт."
        ;;
    off)
        find_nginx
        apply drop_all
        echo "Выключено: сервер работает как до Cloudflare."
        ;;
    *)
        sed -n '4,9s/^# *//p' "${BASH_SOURCE[0]}"
        exit 64
        ;;
esac

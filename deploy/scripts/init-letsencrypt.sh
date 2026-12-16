#!/usr/bin/env bash
# Первичный выпуск сертификата Let's Encrypt для reduction.uz.
#
# Запускается один раз на сервере из корня проекта, когда DNS-записи домена
# уже указывают на этот VPS:
#
#   LETSENCRYPT_EMAIL=admin@example.org ./deploy/scripts/init-letsencrypt.sh
#
# Переменные:
#   LETSENCRYPT_EMAIL  — адрес для уведомлений Let's Encrypt (обязательно);
#   DOMAINS            — домены через пробел (по умолчанию "reduction.uz www.reduction.uz");
#   STAGING=1          — тестовый сервер Let's Encrypt (без лимитов, сертификат не доверенный);
#   DUMMY_ONLY=1       — только временный самоподписанный сертификат (для проверки без DNS).
#
# Дальнейшее продление выполняет сервис certbot из docker-compose.yml автоматически.
set -euo pipefail

cd "$(dirname "$0")/../.."

read -r -a domains <<<"${DOMAINS:-reduction.uz www.reduction.uz}"
primary="${domains[0]}"
live="/etc/letsencrypt/live/${primary}"
compose=(docker compose)

certbot_sh() {
    "${compose[@]}" run --rm --no-deps --entrypoint sh certbot -c "$1"
}

create_dummy() {
    echo ">> Временный самоподписанный сертификат для ${primary}"
    certbot_sh "mkdir -p '${live}' && openssl req -x509 -nodes -newkey rsa:2048 -days 2 \
        -keyout '${live}/privkey.pem' -out '${live}/fullchain.pem' -subj '/CN=${primary}' >/dev/null 2>&1"
}

if ! certbot_sh "test -s '${live}/fullchain.pem'"; then
    create_dummy
else
    echo ">> Сертификат для ${primary} уже есть"
fi

echo ">> Запуск Nginx"
"${compose[@]}" up -d nginx

if [ "${DUMMY_ONLY:-0}" = "1" ]; then
    echo ">> DUMMY_ONLY=1: выпуск настоящего сертификата пропущен"
    exit 0
fi

: "${LETSENCRYPT_EMAIL:?Укажите LETSENCRYPT_EMAIL — адрес для уведомлений о сертификате}"

echo ">> Удаление временного сертификата"
certbot_sh "rm -rf '/etc/letsencrypt/live/${primary}' '/etc/letsencrypt/archive/${primary}' \
    '/etc/letsencrypt/renewal/${primary}.conf'"

args=(certonly --webroot -w /var/www/certbot --cert-name "${primary}"
      --email "${LETSENCRYPT_EMAIL}" --agree-tos --no-eff-email --non-interactive)
for domain in "${domains[@]}"; do
    args+=(-d "${domain}")
done
if [ "${STAGING:-0}" = "1" ]; then
    args+=(--staging)
fi

echo ">> Запрос сертификата Let's Encrypt: ${domains[*]}"
if ! "${compose[@]}" run --rm --no-deps --entrypoint certbot certbot "${args[@]}"; then
    echo "!! Сертификат не выпущен. Проверьте DNS (A-записи) и доступность порта 80." >&2
    create_dummy
    exit 1
fi

echo ">> Перезагрузка Nginx"
"${compose[@]}" exec nginx nginx -s reload
echo ">> Готово: https://${primary}/"

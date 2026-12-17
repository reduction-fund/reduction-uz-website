#!/usr/bin/env bash
# Резервная копия reduction.uz: база PostgreSQL (pg_dump -Fc) и загруженные файлы (media).
#
# Запуск на сервере из корня проекта (например, ежедневно из cron):
#   ./deploy/scripts/backup.sh
#
# Переменные:
#   BACKUP_DIR            — каталог для копий (по умолчанию /var/backups/reduction);
#   BACKUP_KEEP_DAYS      — сколько дней хранить локальные копии (по умолчанию 14);
#   BACKUP_AGE_RECIPIENT  — открытый ключ age: если задан, копии шифруются (нужна утилита age);
#   BACKUP_RCLONE_REMOTE  — удалённое хранилище rclone (например, s3:bucket/reduction): копия
#                           дополнительно отправляется туда (нужна настроенная утилита rclone).
# Секреты в репозитории и в этом скрипте не хранятся.
set -euo pipefail

cd "$(dirname "$0")/../.."

backup_dir="${BACKUP_DIR:-/var/backups/reduction}"
keep_days="${BACKUP_KEEP_DAYS:-14}"
stamp="$(date -u +%Y%m%dT%H%M%SZ)"
compose=(docker compose)

umask 077
mkdir -p "${backup_dir}"
tmp="$(mktemp -d "${backup_dir}/.tmp-${stamp}-XXXX")"
trap 'rm -rf "${tmp}"' EXIT

db_file="${tmp}/db-${stamp}.dump"
media_file="${tmp}/media-${stamp}.tar.gz"

echo ">> Выгрузка базы данных"
"${compose[@]}" exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' >"${db_file}"
# Проверка, что архив читается
"${compose[@]}" exec -T db pg_restore --list >/dev/null <"${db_file}"

echo ">> Архивирование загруженных файлов"
"${compose[@]}" run --rm --no-deps -T --entrypoint tar web -C /app/media --exclude=./.upload-tmp -czf - . >"${media_file}"
gzip -t "${media_file}"

files=("${db_file}" "${media_file}")
if [ -n "${BACKUP_AGE_RECIPIENT:-}" ]; then
    echo ">> Шифрование (age)"
    encrypted=()
    for f in "${files[@]}"; do
        age -r "${BACKUP_AGE_RECIPIENT}" -o "${f}.age" "${f}"
        rm -f "${f}"
        encrypted+=("${f}.age")
    done
    files=("${encrypted[@]}")
fi

(cd "${tmp}" && sha256sum -- * >"SHA256SUMS-${stamp}")
mv "${tmp}"/* "${backup_dir}/"
echo ">> Сохранено в ${backup_dir}:"
for f in "${files[@]}"; do
    ls -lh "${backup_dir}/$(basename "${f}")"
done

if [ -n "${BACKUP_RCLONE_REMOTE:-}" ]; then
    echo ">> Отправка во внешнее хранилище"
    for f in "${files[@]}"; do
        rclone copy "${backup_dir}/$(basename "${f}")" "${BACKUP_RCLONE_REMOTE}"
    done
    rclone copy "${backup_dir}/SHA256SUMS-${stamp}" "${BACKUP_RCLONE_REMOTE}"
fi

echo ">> Удаление локальных копий старше ${keep_days} дн."
find "${backup_dir}" -maxdepth 1 -type f \( -name 'db-*' -o -name 'media-*' -o -name 'SHA256SUMS-*' \) \
    -mtime "+${keep_days}" -print -delete

#!/usr/bin/env bash
# Восстановление reduction.uz из резервной копии, сделанной backup.sh.
#
#   ./deploy/scripts/restore.sh /var/backups/reduction/db-20260101T000000Z.dump \
#                               [/var/backups/reduction/media-20260101T000000Z.tar.gz]
#
# ВНИМАНИЕ: текущая база данных (и media, если указан архив) будут ЗАМЕНЕНЫ.
# Перед восстановлением скрипт просит ввести имя базы данных для подтверждения.
# Зашифрованные копии (*.age) расшифровываются ключом из BACKUP_AGE_IDENTITY (путь к файлу ключа).
set -euo pipefail

cd "$(dirname "$0")/../.."

db_file="${1:?Укажите файл выгрузки базы данных (db-*.dump или db-*.dump.age)}"
media_file="${2:-}"
compose=(docker compose)

for f in "${db_file}" ${media_file:+"${media_file}"}; do
    [ -r "${f}" ] || { echo "Файл не найден: ${f}" >&2; exit 1; }
done

read_backup() {
    case "$1" in
        *.age) age -d -i "${BACKUP_AGE_IDENTITY:?Укажите BACKUP_AGE_IDENTITY для расшифровки}" "$1" ;;
        *) cat "$1" ;;
    esac
}

db_name="$("${compose[@]}" exec -T db sh -c 'printf %s "$POSTGRES_DB"')"
echo "База данных '${db_name}' будет заменена содержимым ${db_file}."
[ -n "${media_file}" ] && echo "Загруженные файлы (media) будут заменены содержимым ${media_file}."
if [ "${RESTORE_CONFIRM:-}" != "${db_name}" ]; then
    read -r -p "Для подтверждения введите имя базы данных: " answer
    [ "${answer}" = "${db_name}" ] || { echo "Отменено."; exit 1; }
fi

echo ">> Остановка приложения"
"${compose[@]}" stop web scheduler

echo ">> Восстановление базы данных"
"${compose[@]}" exec -T db sh -c \
    'dropdb -U "$POSTGRES_USER" --if-exists --force "$POSTGRES_DB" && createdb -U "$POSTGRES_USER" "$POSTGRES_DB"'
read_backup "${db_file}" | "${compose[@]}" exec -T db sh -c \
    'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --no-owner --exit-on-error'

if [ -n "${media_file}" ]; then
    echo ">> Восстановление загруженных файлов"
    read_backup "${media_file}" | "${compose[@]}" run --rm --no-deps -T --entrypoint sh web -c \
        'find /app/media -mindepth 1 -delete && tar -C /app/media -xzf -'
fi

echo ">> Запуск приложения (миграции применяются автоматически)"
"${compose[@]}" up -d web scheduler
echo ">> Восстановление завершено"

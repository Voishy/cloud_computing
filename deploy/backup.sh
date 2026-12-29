#!/bin/sh
# sh /backup.sh                       one backup every day, for ever
# sh /backup.sh now                   one backup
# sh /backup.sh restore <file>        put a backup back, without the accounts deleted since then
# sh /backup.sh restore <file> all    the same with those accounts, also if the database is broken
set -u
umask 077

save() {
    file=/backups/voishy-$(date -u +%Y-%m-%d-%H%M%S).dump
    # Only a file that can be read gets its real name.
    if pg_dump -Fc -f "$file.part" && pg_restore --list "$file.part" >/dev/null &&
        sync "$file.part" && mv "$file.part" "$file"; then
        echo "backup done: $file"
    else
        rm -f "$file.part"
        echo "backup failed" >&2
        return 1
    fi
}

backup() {
    save || return 1
    # 13 days, because this runs once a day and the app promises 14.
    find /backups -name '*.dump' -mmin +18720 -delete
    find /backups -name '*.part' -mmin +600 -delete # left by a crash
}

restore() {
    chosen=/backups/$(basename "$1")
    pg_restore --list "$chosen" >/dev/null || return 1
    if [ "$2" != all ]; then
        psql -qAtc 'SELECT number_hash FROM devices_phone' >/tmp/phones && save || {
            echo "nothing changed. Is the database broken? Then add: all" >&2
            return 1
        }
    fi
    # Into an empty database: tables that are newer than the backup would be in the way.
    dropdb --if-exists --force "$PGDATABASE" && createdb "$PGDATABASE" &&
        pg_restore --exit-on-error --single-transaction -d "$PGDATABASE" "$chosen" || return 1
    # On a new server there are no phones yet, so that says nothing about who left.
    if [ "$2" != all ] && [ -s /tmp/phones ]; then
        psql -qAt -v ON_ERROR_STOP=1 --single-transaction <<'SQL' || return 1
CREATE TEMP TABLE here (number_hash text);
\copy here FROM /tmp/phones
CREATE TEMP TABLE gone AS
    SELECT id FROM devices_phone WHERE number_hash NOT IN (SELECT number_hash FROM here);
DELETE FROM practice_practisedword WHERE practice_id IN
    (SELECT id FROM practice_practice WHERE phone_id IN (SELECT id FROM gone));
DELETE FROM practice_practice WHERE phone_id IN (SELECT id FROM gone);
DELETE FROM devices_phone WHERE id IN (SELECT id FROM gone);
SELECT 'accounts deleted again: ' || count(*) FROM gone;
SQL
    fi
    rm -f /tmp/phones
    echo "restored: $chosen"
}

case "${1:-}" in
now) backup ;;
restore) restore "${2:?which file?}" "${3:-}" || { echo "restore failed" >&2 && exit 1; } ;;
*)
    while true; do
        # A clock that was once ahead leaves files from the future, which would never be old.
        touch /tmp/now
        find /backups -name '*.dump' -newer /tmp/now -exec touch {} +
        # A restart makes no extra backup, and a failed one is tried again in an hour.
        [ -n "$(find /backups -name '*.dump' -mmin -1430)" ] || backup || true
        sleep 3600
    done
    ;;
esac

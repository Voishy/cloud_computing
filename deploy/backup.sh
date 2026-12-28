#!/bin/sh
# "sh /backup.sh now" makes one backup. Without "now" it makes one every day, for ever.
set -u
umask 077

backup() {
    file=/backups/voishy-$(date -u +%Y-%m-%d-%H%M%S).dump
    # Only a file that can be read gets its real name, and only then old ones may go.
    if pg_dump -Fc -f "$file.part" && pg_restore --list "$file.part" >/dev/null &&
        sync "$file.part" && mv "$file.part" "$file"; then
        find /backups -name '*.dump' -mmin +20160 -delete # 14 days
        find /backups -name '*.part' -mmin +600 -delete   # left by a crash
        echo "backup done: $file"
    else
        rm -f "$file.part"
        echo "backup failed" >&2
        return 1
    fi
}

if [ "${1:-}" = now ]; then
    backup
    exit
fi
while true; do
    # A restart makes no extra backup, and a failed one is tried again in an hour.
    [ -n "$(find /backups -name '*.dump' -mmin -1430)" ] || backup || true
    sleep 3600
done

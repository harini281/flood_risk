#!/bin/sh
# Nightly database backup: a compressed pg_dump into /backups at BACKUP_HOUR (UTC),
# keeping BACKUP_KEEP_DAYS days. The first backup is made as soon as the database answers.
# Writes /tmp/backup-heartbeat every few minutes for the health check.
set -eu
: "${BACKUP_HOUR:=2}"
: "${BACKUP_KEEP_DAYS:=7}"
export PGPASSWORD="$POSTGRES_PASSWORD"

backup() {
  name="/backups/flood-$(date -u +%Y-%m-%d).dump"
  tmp="$name.partial"
  if pg_dump -h db -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc -f "$tmp"; then
    mv "$tmp" "$name"
    echo "$(date -u +%FT%TZ) backup written: $(basename "$name") ($(wc -c < "$name") bytes)"
  else
    rm -f "$tmp"
    echo "$(date -u +%FT%TZ) backup FAILED" >&2
  fi
  # Keep BACKUP_KEEP_DAYS days of files.
  find /backups -name 'flood-*.dump' -mtime +"$((BACKUP_KEEP_DAYS - 1))" -print -delete
}

today() { echo "/backups/flood-$(date -u +%Y-%m-%d).dump"; }

have_any() { ls /backups/flood-*.dump >/dev/null 2>&1; }

while true; do
  touch /tmp/backup-heartbeat
  # Every night at BACKUP_HOUR, and straight away (retrying every 5 minutes) until the
  # very first backup exists, so a new server is never without one until 02:00.
  if [ ! -f "$(today)" ]; then
    if [ "$(date -u +%H)" -eq "$BACKUP_HOUR" ] || ! have_any; then
      backup
    fi
  fi
  sleep 300
done

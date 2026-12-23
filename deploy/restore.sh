#!/bin/sh
# Restore the database from one nightly backup. Run on the server, from the project folder:
#   sh deploy/restore.sh flood-2026-12-23.dump
# It stops the API and bot, replaces the whole database with the backup, and starts
# them again. Everything written since that backup is lost, so make a fresh backup first
# if the current data still matters (see docs/deploy.md).
set -eu
FILE="${1:?usage: sh deploy/restore.sh <backup file name, e.g. flood-2026-12-23.dump>}"
COMPOSE="docker compose -f docker-compose.prod.yml --env-file ${ENV_FILE:-.env.prod}"

$COMPOSE exec -T backup test -f "/backups/$FILE" || { echo "No backup named $FILE; see: $COMPOSE exec backup ls /backups" >&2; exit 1; }

echo "Stopping the API, bot and web server..."
$COMPOSE stop web bot api

echo "Replacing the database with $FILE..."
$COMPOSE exec -T backup sh -c '
  export PGPASSWORD="$POSTGRES_PASSWORD"
  dropdb -h db -U "$POSTGRES_USER" --if-exists --force "$POSTGRES_DB"
  createdb -h db -U "$POSTGRES_USER" "$POSTGRES_DB"
  pg_restore -h db -U "$POSTGRES_USER" -d "$POSTGRES_DB" --no-owner --exit-on-error "/backups/'"$FILE"'"
'

echo "Starting everything again..."
$COMPOSE up -d --wait api bot web
echo "Restored from $FILE."

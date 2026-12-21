#!/bin/sh
# Destination must be explicitly configured by the operator.
set -eu
umask 077
cd "$(dirname "$0")/.."
: "${ARCHIVE_DIR:?Set an absolute path to a mounted off-site backup directory}"
case "$ARCHIVE_DIR" in /*) ;; *) exit 2;; esac
mountpoint -q "$ARCHIVE_DIR" || { echo 'Backup mount unavailable'; exit 1; }
docker compose exec -T app python manage.py vault
mkdir -p "$ARCHIVE_DIR/haishu"
docker compose cp app:/vault/. "$ARCHIVE_DIR/haishu/"
find "$ARCHIVE_DIR/haishu" -maxdepth 1 -type f \( -name 'manual-*.hsbak' -o -name 'daily-*.hsbak' \) -mtime +30 -delete


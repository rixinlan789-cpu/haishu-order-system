#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
: "${TRANSFER_DIR:?Choose an absolute directory containing only roster.enc and transfer.key}"
test -s "$TRANSFER_DIR/roster.enc"
test -s "$TRANSFER_DIR/transfer.key"
docker compose exec -T app sh -c 'umask 077; mkdir /tmp/hs-import'
trap "docker compose exec -T app sh -c 'rm -f /tmp/hs-import/roster.enc /tmp/hs-import/transfer.key; rmdir /tmp/hs-import'" EXIT
for item in roster.enc transfer.key; do
  docker compose exec -T app sh -c "umask 077; cat > /tmp/hs-import/$item" < "$TRANSFER_DIR/$item"
done
docker compose exec -T app python manage.py transfer_roster import /tmp/hs-import


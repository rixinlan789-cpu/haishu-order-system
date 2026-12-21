#!/bin/sh
# Install from cron on the host. No email is sent unless ALERT_TO is supplied.
set -eu
cd "$(dirname "$0")/.."
host=$(sed -n 's/^PUBLIC_HOST=//p' .env)
if curl --max-time 12 -fsS "https://$host/api/health" | grep -Eq '"ok":[[:space:]]*true'; then
    exit 0
fi
msg="Haishu health check failed: $host"
logger -t haishu "$msg"
if [ -n "${ALERT_TO:-}" ]; then
    printf '%s\n' "$msg" | mail -s 'Haishu service alert' "$ALERT_TO"
fi
exit 1


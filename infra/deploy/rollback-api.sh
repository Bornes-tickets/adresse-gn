#!/bin/bash
# Exécuté SUR LE SERVEUR. Restaure la dernière sauvegarde (ou celle donnée en argument).
# Usage : rollback-api.sh [app_YYYYMMDD_HHMMSS.tar.gz]
set -euo pipefail
APP=/srv/adresse-gn/app
BK=/root/backups/api
SERVICE=adresse-gn-api
HEALTH=http://127.0.0.1:18770/api/health/
LOG=/srv/adresse-gn/deploy-history.log
FILE="${1:-$(ls -1t "$BK"/app_*.tar.gz | head -1)}"
[ -f "$FILE" ] || FILE="$BK/$FILE"
[ -f "$FILE" ] || { echo "Sauvegarde introuvable"; exit 1; }
echo "Restauration : $FILE"
tar -xzf "$FILE" -C "$APP"
chown -R adressegn:adressegn "$APP" 2>/dev/null || true
systemctl restart "$SERVICE"; sleep 5
systemctl is-active "$SERVICE"
echo -n "health: "; curl -s -o /dev/null -w "%{http_code}\n" "$HEALTH" || true
echo "$(date +%Y%m%d_%H%M%S) ROLLBACK $FILE" >> "$LOG"

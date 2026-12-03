#!/bin/bash
# Sauvegarde logique de la base Supabase (schémas métier + comptes), exécutée chaque nuit par systemd.
# Les variables DB_* viennent de systemd (EnvironmentFile=/etc/adresse-gn/api.env).
set -euo pipefail

PGBIN=/usr/lib/postgresql/17/bin
DEST=/root/backups/db
KEEP_DAYS=14
TS=$(date +%Y%m%d_%H%M%S)
FILE="$DEST/adresse-gn_$TS.dump"
LOG="$DEST/backup.log"

mkdir -p "$DEST"; chmod 700 "$DEST"
export PGPASSWORD="${DB_PASSWORD:?DB_PASSWORD absent}" PGSSLMODE=require

echo "$(date -Is) début" >> "$LOG"
"$PGBIN/pg_dump" -h "$DB_HOST" -p "${DB_PORT:-5432}" -U "$DB_USER" -d "$DB_NAME" \
  -Fc -Z 6 --no-owner --no-privileges \
  -n public -n private -n maps -n auth \
  -f "$FILE.partial"

# Contrôle d'intégrité : l'archive doit être lisible et contenir des tables
TABLES=$("$PGBIN/pg_restore" -l "$FILE.partial" | grep -c " TABLE " || true)
if [ "$TABLES" -lt 10 ]; then
  echo "$(date -Is) ECHEC archive suspecte ($TABLES tables)" >> "$LOG"
  rm -f "$FILE.partial"; exit 1
fi
mv "$FILE.partial" "$FILE"
sha256sum "$FILE" > "$FILE.sha256"
SIZE=$(du -h "$FILE" | cut -f1)
echo "$(date -Is) OK $FILE ($SIZE, $TABLES tables)" >> "$LOG"

# Rotation
find "$DEST" -name 'adresse-gn_*.dump*' -mtime +"$KEEP_DAYS" -delete
echo "OK $FILE ($SIZE, $TABLES tables)"

#!/bin/bash
# Diagnostic LECTURE SEULE avant de configurer les sauvegardes. N'affiche jamais le mot de passe.
# Les variables DB_* viennent de systemd (EnvironmentFile). Le fichier n'est jamais lu directement.
set -u
DB_HOST="${DB_HOST:-}"; DB_PORT="${DB_PORT:-5432}"; DB_NAME="${DB_NAME:-}"; DB_USER="${DB_USER:-}"; DB_PASSWORD="${DB_PASSWORD:-}"
echo "== Base"
echo "hôte: ${DB_HOST:-?}  port: ${DB_PORT:-5432}  base: ${DB_NAME:-?}  utilisateur: ${DB_USER:-?}"
case "${DB_HOST:-}" in
  127.*|localhost|"") echo "-> base LOCALE au serveur" ;;
  *supabase*) echo "-> base SUPABASE (hébergée)" ;;
  *) echo "-> base DISTANTE (autre hébergeur ou autre machine)" ;;
esac
echo; echo "== Outils"
for t in pg_dump pg_restore psql; do
  if command -v $t >/dev/null; then echo "$t: $($t --version)"; else echo "$t: ABSENT"; fi
done
echo; echo "== Serveur Postgres et taille"
if command -v psql >/dev/null; then
  PGPASSWORD="$DB_PASSWORD" psql -h "$DB_HOST" -p "${DB_PORT:-5432}" -U "$DB_USER" -d "$DB_NAME" -At \
    -c "select version();" \
    -c "select 'taille base: '||pg_size_pretty(pg_database_size(current_database()));" \
    -c "select 'extensions: '||string_agg(extname,', ') from pg_extension;" \
    -c "select 'schemas: '||string_agg(nspname,', ') from pg_namespace where nspname !~ '^pg_' and nspname<>'information_schema';" 2>&1 | head -12
else
  echo "psql absent : taille non vérifiée"
fi
echo; echo "== Espace disque"
df -h / /root /srv 2>/dev/null | sort -u
echo; echo "== Sauvegardes ou tâches planifiées existantes"
ls -la /root/backups 2>/dev/null | head -8
systemctl list-timers --all 2>/dev/null | grep -i "backup\|dump" || echo "aucun timer de sauvegarde"
crontab -l 2>/dev/null | grep -i "dump\|backup" || echo "aucune tâche cron de sauvegarde"

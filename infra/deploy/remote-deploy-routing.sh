#!/bin/bash
# Execute SUR LE SERVEUR par deploy-routing.ps1.
# Usage : remote-deploy-routing.sh <sha>
# Installe les fichiers de /root/releases/routing-<sha>.tar.gz (chemins apps/api/...) dans /srv/viago/app,
# verifie Django, redemarre viago-routing et revient en arriere si le controle ou le demarrage echoue.
set -euo pipefail

SHA="${1:?sha manquant}"
APP=/srv/viago/app
VENV=/srv/viago/.venv
SERVICE=viago-routing
PORT=18765
TAR="/root/releases/routing-$SHA.tar.gz"
BK=/root/backups/routing
LOG=/srv/viago/deploy-history.log
TS=$(date +%Y%m%d_%H%M%S)

[ -f "$TAR" ] || { echo "Archive introuvable : $TAR"; exit 1; }
mkdir -p "$BK/$TS/files" /root/releases/work
W=$(mktemp -d /root/releases/work/XXXXXX)
tar -xzf "$TAR" -C "$W"
[ -d "$W/apps/api" ] || { echo "Archive invalide"; exit 1; }

# Liste relative a apps/api (= racine de /srv/viago/app)
( cd "$W/apps/api" && find . -type f | sed 's#^\./##' ) > "$BK/$TS/list.txt"
echo "== Fichiers concernes"; cat "$BK/$TS/list.txt"

: > "$BK/$TS/new_files.txt"
while read -r f; do
  if [ -f "$APP/$f" ]; then
    mkdir -p "$BK/$TS/files/$(dirname "$f")"; cp -p "$APP/$f" "$BK/$TS/files/$f"
  else
    echo "$f" >> "$BK/$TS/new_files.txt"
  fi
done < "$BK/$TS/list.txt"

rollback() {
  echo "!! ECHEC : retour a la version precedente"
  [ -d "$BK/$TS/files" ] && cp -a "$BK/$TS/files/." "$APP/"
  while read -r f; do [ -n "$f" ] && rm -f "$APP/$f"; done < "$BK/$TS/new_files.txt"
  systemctl restart "$SERVICE"; sleep 3; systemctl is-active "$SERVICE" || true
  echo "$TS ROLLBACK_AUTO $SHA" >> "$LOG"
  exit 1
}

echo "== Installation"
cp -a "$W/apps/api/." "$APP/"
# Fins de ligne Unix
while read -r f; do sed -i 's/\r$//' "$APP/$f"; done < "$BK/$TS/list.txt"

echo "== Verification Django"
if ! systemd-run --wait --pipe --collect --quiet -p User=viagoapi -p EnvironmentFile=/etc/viago/viago.env \
     -p WorkingDirectory="$APP" -p PrivateTmp=no "$VENV/bin/python" manage.py check; then
  rollback
fi

echo "== Tests de calcul (duree + manoeuvres)"
if ! systemd-run --wait --pipe --collect --quiet -p User=viagoapi -p EnvironmentFile=/etc/viago/viago.env \
     -p WorkingDirectory="$APP" -p PrivateTmp=no "$VENV/bin/python" manage.py shell -c \
     "import sys,unittest; r=unittest.TextTestRunner(verbosity=1).run(unittest.defaultTestLoader.loadTestsFromNames(['routing.test_viago_geometry','routing.test_viago_maneuvers'])); sys.exit(0 if r.wasSuccessful() else 1)"; then
  rollback
fi

echo "== Redemarrage"
systemctl restart "$SERVICE"
sleep 4
systemctl is-active "$SERVICE" >/dev/null || rollback
CODE=$(curl -s -o /dev/null -w '%{http_code}' "http://127.0.0.1:$PORT/" || true)
echo "routage (port $PORT) : HTTP $CODE"
[ "$CODE" != "000" ] || rollback

rm -rf "$W"
echo "$TS DEPLOY_OK $SHA ($(wc -l < "$BK/$TS/list.txt") fichiers)" >> "$LOG"
ls -1dt "$BK"/20* 2>/dev/null | tail -n +11 | xargs -r rm -rf
echo "DEPLOY_ROUTING_OK  version=$SHA"

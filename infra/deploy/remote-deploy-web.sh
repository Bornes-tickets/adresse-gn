#!/bin/bash
# Exécuté SUR LE SERVEUR par deploy-web.ps1.
# Usage : remote-deploy-web.sh <sha>
# Installe les fichiers de /root/releases/web-<sha>.tar.gz dans /srv/viago-web/app, reconstruit Next.js,
# redémarre viago-web, et revient en arrière (fichiers + build) si la construction ou le démarrage échoue.
set -euo pipefail

SHA="${1:?sha manquant}"
ROOT=/srv/viago-web/app
WB=$ROOT/apps/web
SERVICE=viago-web
TAR="/root/releases/web-$SHA.tar.gz"
BK=/root/backups/web
LOG=/srv/viago-web/deploy-history.log
TS=$(date +%Y%m%d_%H%M%S)
BUILD_LOG="/tmp/web-build-$SHA.log"

[ -f "$TAR" ] || { echo "Archive introuvable : $TAR"; exit 1; }
mkdir -p "$BK/$TS/files" /root/releases/work
W=$(mktemp -d /root/releases/work/XXXXXX)
tar -xzf "$TAR" -C "$W"
[ -d "$W/apps" ] || { echo "Archive invalide"; exit 1; }

echo "== Fichiers concernés"
( cd "$W" && find apps -type f ) | tee "$BK/$TS/list.txt"

# Sauvegarde des fichiers existants
: > "$BK/$TS/new_files.txt"
while read -r f; do
  if [ -f "$ROOT/$f" ]; then
    mkdir -p "$BK/$TS/files/$(dirname "$f")"; cp -p "$ROOT/$f" "$BK/$TS/files/$f"
  else
    echo "$f" >> "$BK/$TS/new_files.txt"
  fi
done < "$BK/$TS/list.txt"
rm -rf "$WB/.next.prev"; cp -a "$WB/.next" "$WB/.next.prev"

rollback() {
  echo "!! ÉCHEC : retour à la version précédente"
  [ -d "$BK/$TS/files/apps" ] && cp -a "$BK/$TS/files/apps/." "$ROOT/apps/"
  while read -r f; do [ -n "$f" ] && rm -f "$ROOT/$f"; done < "$BK/$TS/new_files.txt"
  rm -rf "$WB/.next.bad"; mv "$WB/.next" "$WB/.next.bad" 2>/dev/null || true
  mv "$WB/.next.prev" "$WB/.next"
  systemctl restart "$SERVICE"; sleep 4; systemctl is-active "$SERVICE" || true
  echo "$TS ROLLBACK_AUTO $SHA" >> "$LOG"
  exit 1
}

echo "== Installation"
cp -a "$W/apps/." "$ROOT/apps/"
chown -R viagoweb:viagoweb $(sed "s#^#$ROOT/#" "$BK/$TS/list.txt" | tr '\n' ' ') 2>/dev/null || true

# Dependances : seulement si le package.json de l'application a change (deploiement complet).
if [ -f "$W/apps/web/package.json" ] && ! cmp -s "$BK/$TS/files/apps/web/package.json" "$ROOT/apps/web/package.json"; then
  echo "== Dependances (package.json modifie)"
  if ! sudo -H -u viagoweb bash -c "cd $ROOT && npm install --no-audit --no-fund" > "/tmp/web-npm-$SHA.log" 2>&1; then
    echo "Installation des dependances en echec, fin du journal :"; tail -15 "/tmp/web-npm-$SHA.log"
    rollback
  fi
fi

echo "== Construction de l'application (plusieurs minutes)"
if ! sudo -H -u viagoweb env NEXT_TELEMETRY_DISABLED=1 NODE_OPTIONS=--max-old-space-size=4096 \
     bash -c "cd $ROOT && npm run build -w apps/web" > "$BUILD_LOG" 2>&1; then
  echo "Construction en échec, fin du journal :"; tail -15 "$BUILD_LOG"
  rollback
fi
tail -3 "$BUILD_LOG"

echo "== Redémarrage"
systemctl restart "$SERVICE"
sleep 6
systemctl is-active "$SERVICE" >/dev/null || rollback

PORT=$(systemctl show "$SERVICE" -p ExecStart 2>/dev/null | grep -oE '(-p|--port)[ =]+[0-9]+' | grep -oE '[0-9]+' | head -1 || true)
if [ -n "${PORT:-}" ]; then
  CODE=$(curl -s -o /dev/null -w '%{http_code}' "http://127.0.0.1:$PORT/viago" || true)
  echo "viago (port $PORT) : HTTP $CODE"
  case "$CODE" in 2*|3*) : ;; *) rollback ;; esac
else
  echo "(port du service non détecté : vérification limitée à l'état du service)"
fi

rm -rf "$W"
echo "$TS DEPLOY_OK $SHA ($(wc -l < "$BK/$TS/list.txt") fichiers)" >> "$LOG"
ls -1dt "$BK"/20* 2>/dev/null | tail -n +11 | xargs -r rm -rf
echo "DEPLOY_WEB_OK  version=$SHA"

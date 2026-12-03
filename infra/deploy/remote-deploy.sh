#!/bin/bash
# Exécuté SUR LE SERVEUR par deploy-api.ps1.
# Usage : remote-deploy.sh <sha> [branche]
# Déploie l'archive /root/releases/adresse-gn-api-<sha>.tar.gz (issue de Git),
# sauvegarde l'état courant, vérifie, redémarre, et revient en arrière si la santé échoue.
set -euo pipefail

SHA="${1:?sha manquant}"
BRANCH="${2:-inconnue}"
APP=/srv/adresse-gn/app
VENV=/srv/adresse-gn/venv
SERVICE=adresse-gn-api
HEALTH=http://127.0.0.1:18770/api/health/
REL=/root/releases
BK=/root/backups/api
LOG=/srv/adresse-gn/deploy-history.log
TS=$(date +%Y%m%d_%H%M%S)
TAR="$REL/adresse-gn-api-$SHA.tar.gz"
RUN="systemd-run --wait --pipe --collect -p User=adressegn -p EnvironmentFile=/etc/adresse-gn/api.env -p WorkingDirectory=$APP -p PrivateTmp=no"

[ -f "$TAR" ] || { echo "Archive introuvable : $TAR"; exit 1; }
mkdir -p "$BK" "$REL/work"

PREVIOUS="inconnue"
[ -f "$APP/VERSION" ] && PREVIOUS=$(cat "$APP/VERSION")

echo "== Sauvegarde de la version actuelle ($PREVIOUS)"
tar -czf "$BK/app_$TS.tar.gz" -C "$APP" --exclude=__pycache__ .
echo "$PREVIOUS" > "$BK/app_$TS.version"

W=$(mktemp -d "$REL/work/XXXXXX")
tar -xzf "$TAR" -C "$W"
SRC="$W/api"
[ -f "$SRC/manage.py" ] || { echo "Archive invalide (manage.py absent)"; exit 1; }

REQ_CHANGED=0
if [ -f "$APP/requirements.txt" ] && ! cmp -s "$APP/requirements.txt" "$SRC/requirements.txt"; then
  REQ_CHANGED=1
fi

rollback() {
  echo "!! ÉCHEC : retour à la version précédente ($PREVIOUS)"
  tar -xzf "$BK/app_$TS.tar.gz" -C "$APP"
  chown -R adressegn:adressegn "$APP" 2>/dev/null || true
  systemctl restart "$SERVICE"; sleep 4
  systemctl is-active "$SERVICE" || true
  echo "$TS ROLLBACK_AUTO $SHA -> $PREVIOUS ($BRANCH)" >> "$LOG"
  exit 1
}

echo "== Installation de la version $SHA"
cp -a "$SRC/." "$APP/"
echo "$SHA" > "$APP/VERSION"
chown -R adressegn:adressegn "$APP" 2>/dev/null || true

echo "== Vérification Django"
$RUN "$VENV/bin/python" manage.py check 2>&1 | tail -3 || rollback

echo "== Redémarrage"
systemctl restart "$SERVICE"
OK=0
for i in $(seq 1 15); do
  sleep 2
  CODE=$(curl -s -o /dev/null -w "%{http_code}" "$HEALTH" || true)
  if [ "$CODE" = "200" ]; then OK=1; break; fi
done
[ "$OK" = "1" ] || rollback

rm -rf "$W"
echo "$TS DEPLOY_OK $SHA (avant: $PREVIOUS) branche=$BRANCH" >> "$LOG"
# Conserver les 15 dernières sauvegardes
ls -1t "$BK"/app_*.tar.gz 2>/dev/null | tail -n +16 | xargs -r rm -f

echo "health: 200"
[ "$REQ_CHANGED" = "1" ] && echo "ATTENTION : requirements.txt a changé — installez les dépendances : $VENV/bin/pip install -r $APP/requirements.txt puis redémarrez $SERVICE"
echo "DEPLOY_OK  version=$SHA  (annuler : bash /root/rollback-api.sh)"

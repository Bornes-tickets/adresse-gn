#!/bin/bash
# Remplace DJANGO_SECRET_KEY sans jamais l'afficher. Sauvegarde le fichier, vérifie la santé, restaure si échec.
set -euo pipefail
ENVF=/etc/adresse-gn/api.env
BAK=/root/api.env.bak_$(date +%Y%m%d_%H%M%S)
cp -p "$ENVF" "$BAK"
NEW=$(python3 -c 'import secrets;print(secrets.token_urlsafe(60))')
grep -q '^DJANGO_SECRET_KEY=' "$ENVF" || { echo "DJANGO_SECRET_KEY absente"; exit 1; }
sed -i "s|^DJANGO_SECRET_KEY=.*|DJANGO_SECRET_KEY=$NEW|" "$ENVF"
systemctl restart adresse-gn-api; sleep 5
CODE=$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:18770/api/health/ || true)
if [ "$CODE" != "200" ]; then
  cp -p "$BAK" "$ENVF"; systemctl restart adresse-gn-api
  echo "ECHEC (santé $CODE) : ancienne clé restaurée"; exit 1
fi
echo "OK : clé remplacée (santé 200). Ancienne copie : $BAK"

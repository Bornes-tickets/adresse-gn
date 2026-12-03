#!/bin/bash
# À exécuter UNE FOIS sur le serveur (root) : installe pg_dump 17, le script et le planning quotidien.
set -euo pipefail
cd "$(dirname "$0")"

if [ ! -x /usr/lib/postgresql/17/bin/pg_dump ]; then
  echo "== Installation du client PostgreSQL 17"
  apt-get update -qq
  apt-get install -y -qq postgresql-client-17
fi
/usr/lib/postgresql/17/bin/pg_dump --version

install -m 750 backup-db.sh /usr/local/sbin/adresse-gn-backup-db
sed -i 's/\r$//' /usr/local/sbin/adresse-gn-backup-db

cat > /etc/systemd/system/adresse-gn-backup-db.service <<'UNIT'
[Unit]
Description=Sauvegarde de la base Adresse GN
[Service]
Type=oneshot
EnvironmentFile=/etc/adresse-gn/api.env
ExecStart=/usr/local/sbin/adresse-gn-backup-db
UNIT

cat > /etc/systemd/system/adresse-gn-backup-db.timer <<'UNIT'
[Unit]
Description=Sauvegarde quotidienne de la base Adresse GN
[Timer]
OnCalendar=*-*-* 02:30:00 UTC
RandomizedDelaySec=300
Persistent=true
[Install]
WantedBy=timers.target
UNIT

systemctl daemon-reload
systemctl enable --now adresse-gn-backup-db.timer
echo "== Première sauvegarde maintenant"
systemctl start adresse-gn-backup-db.service
tail -3 /root/backups/db/backup.log
echo "== Planning"
systemctl list-timers adresse-gn-backup-db.timer --no-pager | head -3

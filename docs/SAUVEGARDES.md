# Sauvegardes de la base

- **Quoi :** schémas `public`, `private`, `maps` et `auth` de la base Supabase, au format `pg_dump` compressé.
- **Quand :** chaque nuit à 02:30 UTC (systemd `adresse-gn-backup-db.timer`).
- **Où :** `/root/backups/db/` sur le serveur, 14 jours conservés. Journal : `/root/backups/db/backup.log`.
- **Contrôle :** chaque archive est relue (`pg_restore -l`) et reçoit une empreinte `.sha256`. Une archive suspecte est rejetée.

## Vérifier
    ssh root@viago-vps.tail2e1adc.ts.net "tail -5 /root/backups/db/backup.log; ls -lh /root/backups/db | tail -4"

## Lancer une sauvegarde maintenant
    ssh root@viago-vps.tail2e1adc.ts.net "systemctl start adresse-gn-backup-db.service; tail -2 /root/backups/db/backup.log"

## Restaurer (principe)
1. Ne jamais restaurer directement sur la production sans copie : créer d'abord un projet/une base de test.
2. `pg_restore --no-owner --no-privileges -d <base_cible> <fichier.dump>` (client PostgreSQL 17).
3. Sur une base Supabase neuve, les extensions (postgis, uuid-ossp, pgcrypto, unaccent) doivent exister avant.

## Limite à connaître
Les sauvegardes sont sur le **même serveur** que l'API : elles protègent d'une erreur de données, pas de la perte du serveur.
Copier régulièrement un fichier hors du serveur (poste local ou stockage distant).

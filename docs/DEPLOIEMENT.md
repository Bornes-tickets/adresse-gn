# Déploiement de l'API

## Principe
Le serveur reçoit **uniquement ce qui est commité dans Git** (`git archive`). Il garde l'identifiant de version
dans `/srv/adresse-gn/app/VERSION` et l'historique dans `/srv/adresse-gn/deploy-history.log`.

## Déployer
1. Commitez vos changements d'`apps/api`.
2. `.\infra\deploy\deploy-api.ps1`

Le script : sauvegarde l'état courant → installe la nouvelle version → `manage.py check` → redémarre →
teste `/api/health/` → **retour arrière automatique** si la santé échoue.

## Annuler
`ssh root@viago-vps.tail2e1adc.ts.net "bash /root/rollback-api.sh"` (dernière sauvegarde) ou avec le nom d'un fichier de `/root/backups/api/`.

## Quelle version tourne ?
`ssh root@viago-vps.tail2e1adc.ts.net "cat /srv/adresse-gn/app/VERSION; tail -5 /srv/adresse-gn/deploy-history.log"`

## Limites actuelles
- Les fichiers présents sur le serveur mais absents de Git ne sont pas supprimés (déploiement non destructif).
- Si `requirements.txt` change, le script le signale : installer les dépendances à la main.
- Les migrations SQL (`supabase/migrations`) restent appliquées séparément.

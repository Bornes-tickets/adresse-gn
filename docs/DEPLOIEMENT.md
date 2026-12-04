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

# Déploiement de l'application web (Viago sur le serveur)

Le service `viago-web` (dossier `/srv/viago-web/app`) est celui que charge l'application Android Viago DEV
(`https://viago-vps.tail2e1adc.ts.net/viago`). Un changement local n'y apparaît qu'après déploiement.

1. Commitez les fichiers modifiés.
2. `.\infra\deploy\deploy-web.ps1 -Files apps/web/src/app/viago/viago-place-sheet.tsx` (liste explicite des fichiers).

Le script envoie uniquement ces fichiers (depuis Git), sauvegarde les versions en place et le build précédent,
reconstruit Next.js (quelques minutes), redémarre `viago-web` et **revient en arrière tout seul** en cas d'échec.
Sauvegardes : `/root/backups/web/`. Historique : `/srv/viago-web/deploy-history.log`.

## Service de routage (calcul d'itinéraires)

Le service `viago-routing` (gunicorn, port local 18765) vit dans `/srv/viago/app`, **distinct** de l'API principale
(`/srv/adresse-gn/app`, déployée par `deploy-api.ps1`). Il porte le guidage : manœuvres, ronds-points, limites de vitesse, durées.

1. Commiter les fichiers.
2. `.\infra\deploy\deploy-routing.ps1 -Files apps/api/routing/viago_maneuvers.py,apps/api/routing/viago_geometry.py`

Sauvegarde dans `/root/backups/routing/`, contrôle Django, redémarrage, **retour arrière automatique** en cas d'échec.
Historique : `/srv/viago/deploy-history.log`. Le fichier de réglages `config/settings_viago_vps.py` n'est pas encore suivi dans le dépôt.

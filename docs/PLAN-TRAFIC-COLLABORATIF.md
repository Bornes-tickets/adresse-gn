# Viago — Trafic collaboratif (durées apprises des trajets réels)

Statut : PLAN (rien n'est implémenté). Rédigé le 2026-12-05.

## 1. Objectif et principe

Remplacer progressivement les durées *estimées* (majoration urbaine, heures de pointe, plafond 40 km/h à Conakry)
par des vitesses *mesurées* : pour chaque tronçon de route et chaque tranche horaire, la vitesse médiane observée
sur les trajets réels des utilisateurs.

On ne mémorise PAS des itinéraires. On mémorise des **mesures anonymes de vitesse par tronçon**.

Résultat attendu : durées plus justes, qui s'améliorent seules quartier par quartier ; base pour un trafic temps réel (phase 4).

## 2. Règles de vie privée (non négociables, à valider avant tout code)

1. **Consentement explicite, désactivé par défaut** : interrupteur « Aider à améliorer les durées de trajet »
   (Paramètres Viago), expliqué en une phrase claire. Refus = aucun envoi, aucune file d'attente locale.
2. **Aucun identifiant** : pas de compte, pas d'identifiant d'appareil, pas d'adresse IP conservée, pas de jeton lié à une personne.
   Chaque envoi est indépendant ; rien ne permet de relier deux envois d'une même personne.
3. **Aucune coordonnée GPS envoyée** : le téléphone envoie des positions *le long de l'itinéraire* (mètres depuis le départ),
   jamais de latitude/longitude. Le serveur retrouve les tronçons à partir de l'itinéraire qu'il a lui-même calculé.
4. **Début et fin masqués** : les 300 premiers et 300 derniers mètres d'un trajet ne sont jamais envoyés (domicile, travail).
5. **Seuil d'agrégation (k-anonymat)** : une vitesse n'est utilisée que si elle provient d'au moins **5 trajets distincts**
   dans la même tranche horaire ; sinon elle est ignorée (on garde l'estimation).
6. **Pas de stockage fin** : les lots bruts sont supprimés après agrégation (≤ 24 h) ; seules les statistiques par tronçon restent.
7. **Texte de confidentialité** mis à jour (`/confidentialite`) avant mise en production, avec : ce qui est collecté,
   pourquoi, durée de conservation, comment désactiver.
8. Aucune mesure collectée pour le profil piéton (inutile, plus sensible).

## 3. Ce qui existe déjà et qu'on réutilise

- Suivi de progression sur l'itinéraire côté appli (`viago-progress.ts` : mètres parcourus sur la route, écart latéral).
- Qualité GPS déjà filtrée (précision, âge, mouvement confirmé « moving » dans `page.tsx`).
- Calcul de durée par tronçon côté serveur (`viago_geometry.py` : `_seconds_for_state`, `_effective_speed`,
  `_urban_factor`, `_rush_factor`) et liste des tronçons de la route (`edges` dans le cache de route).
- Déploiement avec sauvegarde, tests automatiques et retour arrière (`deploy-routing.ps1`).

## 4. Architecture proposée

```
Téléphone                       Serveur (viago-routing)                    Base
---------                       -----------------------                    ----
guidage actif + consentement
  -> mesure : (décalage sur la    POST /viago/api/traffic/                  viago_traffic.raw_batch
     route en m, durée, en           valide, masque, convertit             (supprimé après agrégation)
     mouvement ?) par pas de         décalage -> tronçon (edge_id)
     ~100 m                          via la route (route_token)
  -> lot envoyé en fin de trajet                                           viago_traffic.edge_speed
     (ou à la reconnexion)        tâche d'agrégation (toutes les 15 min)   (edge_id, tranche, n_trajets,
                                   médiane par tronçon × tranche            médiane km/h, maj)
                                  calcul de durée : lit edge_speed
                                   si n_trajets >= 5, sinon estimation
```

### 4.1 Lien itinéraire ↔ tronçons : `route_token`
Le serveur renvoie avec chaque itinéraire un **jeton opaque** (ex. 128 bits aléatoires) et garde en mémoire/cache
(Redis ou table à durée de vie 6 h) la liste des tronçons de cette route avec leur décalage cumulé.
Le téléphone renvoie ce jeton avec ses mesures ; le serveur convertit « de 1 200 m à 1 300 m » en tronçons.
Le jeton n'est pas lié à une personne et expire seul.

### 4.2 Contenu d'un lot (exemple)
```json
{ "route_token": "…", "profile": "car", "tz_hour_slot": 8, "dow": 1,
  "bins": [ {"from_m": 300, "to_m": 400, "seconds": 22, "moving": true}, … ] }
```
- `tz_hour_slot` et `dow` : heure locale (UTC à Conakry) et jour de semaine, arrondis (pas de timestamp précis).
- Un « bin » est ignoré s'il contient un arrêt (vitesse < 3 km/h plus de 5 s) sauf s'il est marqué « circulation dense »
  (voir 6) ; un arrêt à un feu/une pompe ne doit pas fausser la vitesse du tronçon.
- Taille d'un lot : quelques Ko, compressé.

### 4.3 Tables (schéma séparé `viago_traffic`, jamais dans `maps_routing_stage`)
- `raw_batch(id, received_at, route_edges jsonb, bins jsonb, profile, dow, hour_slot)` — suppression ≤ 24 h.
- `edge_speed(edge_id, profile, dow, hour_slot, trips int, median_kmh real, p25_kmh, p75_kmh, updated_at)` — clé primaire
  (edge_id, profile, dow, hour_slot).
- `edge_speed_global(edge_id, profile, trips, median_kmh)` — repli si une tranche est vide mais le tronçon a assez de données.
Droits : un rôle d'écriture dédié ; le rôle de lecture du routage ne voit que `edge_speed*`. Le graphe routier reste en lecture seule.

### 4.4 Agrégation
- Tâche planifiée (timer systemd) toutes les 15 minutes : lit `raw_batch`, calcule les vitesses par bin, met à jour
  `edge_speed` avec une **médiane glissante** (fenêtre 8 semaines, pondération décroissante) puis supprime les lots traités.
- Filtres : vitesse < 3 ou > 130 km/h rejetée ; précision GPS > 40 m rejetée côté appli ; tronçons < 30 m ignorés ;
  un trajet unique ne compte qu'une fois par tronçon et par tranche (évite qu'un seul conducteur domine).

### 4.5 Utilisation dans le calcul de durée
Dans `_seconds_for_state` : si `edge_speed` a ≥ 5 trajets pour (tronçon, profil, jour, heure) → vitesse mesurée,
**sans** majoration urbaine ni heure de pointe (déjà incluses dans la mesure). Sinon → estimation actuelle.
Le choix de l'itinéraire (coûts) n'est PAS modifié au début ; seule la durée affichée l'est (même règle qu'aujourd'hui).
Interrupteur de secours : `VIAGO_TRAFFIC_LEARNED=0` pour revenir aux estimations en une commande.

## 5. Phases

### Phase 0 — Cadrage (0,5 j)
Valider les règles de la section 2, le texte de consentement, les seuils (k = 5, 300 m, 100 m par bin).
Décider : Redis ou table pour `route_token`. Vérifier le rôle PostgreSQL d'écriture.

### Phase 1 — Collecte (3 à 4 j)
- Serveur : `route_token` + cache des tronçons ; endpoint `POST /viago/api/traffic/` (validation stricte, limite de taille,
  limitation de débit par IP sans la stocker) ; tables `viago_traffic.*` ; migration contrôlée.
- Appli : interrupteur de consentement ; calcul des bins pendant le guidage ; file locale (lot en fin de trajet,
  renvoi à la reconnexion, plafond de 20 lots) ; masquage début/fin ; rien envoyé hors consentement.
- Tests : unitaires (masquage, filtres, conversion décalage → tronçon), un test d'intégration avec route simulée.
- Déploiement : collecte uniquement, **aucun effet sur les durées affichées**.

### Phase 2 — Agrégation et contrôle (2 j)
- Tâche d'agrégation + suppression des lots bruts.
- Script `infra/ops/inspect-traffic.py` (lecture seule) : nombre de trajets/jour, tronçons couverts, couverture de Conakry,
  distribution des vitesses. Sert à décider quand passer à la phase 3.

### Phase 3 — Durées apprises (2 j)
- `_seconds_for_state` lit `edge_speed` (seuil k ≥ 5) avec repli sur les estimations.
- Comparaison avant/après sur des trajets de référence (Ratoma → Kaloum, etc.) ; mode « ombre » d'abord :
  on journalise l'écart estimation vs mesure sans l'afficher.
- Déploiement progressif : variable d'environnement, retour arrière immédiat.

### Phase 4 — Temps réel (plus tard)
Vitesses des 15 dernières minutes par tronçon → bouchons en direct, ré-itinéraire automatique, couleurs du trafic sur la carte.
Nécessite beaucoup plus d'utilisateurs ; à décider selon les données de la phase 2.

## 6. Points délicats et décisions à prendre

- **Embouteillage vs arrêt** : un arrêt long n'est pas une vitesse de circulation. Règle proposée : dans un bin,
  durée = temps en mouvement + arrêts ≤ 5 s ; au-delà on marque le bin « congestion » (vitesse conservée, comptée à part).
- **Couverture** : au démarrage, seuls les grands axes de Conakry auront ≥ 5 trajets/tranche. Objectif réaliste :
  semaines pour les principaux axes, mois pour l'intérieur du pays. Les tranches peuvent être élargies
  (matin / midi / soir / nuit × semaine / week-end) si les données manquent.
- **Fraude/pollution** : un seul mauvais envoi ne compte que pour 1 trajet sur ≥ 5 ; médiane robuste ; plafonds de vitesse.
- **Moto vs voiture** : profils séparés ; la moto n'est jamais supposée plus lente que la voiture (règle actuelle conservée).
- **Réseau faible** : lots petits, file locale, aucun blocage du guidage si l'envoi échoue.
- **Légal** : mention dans `/confidentialite` et `/mentions-legales`, base légale = consentement ; vérifier les exigences
  guinéennes sur les données de localisation avant la mise en production.
- **Charge** : à 1 000 trajets/jour, ~3 Mo/jour de lots bruts : négligeable.

## 7. Critères de réussite

- Phase 1 : ≥ 95 % des lots reçus valides ; aucun champ de position dans la base ; consentement refusé = 0 requête.
- Phase 3 : sur les trajets de référence où les données existent, l'écart médian durée affichée / durée réelle passe sous 15 %
  (aujourd'hui : estimations réglées à la main, écart variable).
- À tout moment : retour aux estimations par `VIAGO_TRAFFIC_LEARNED=0` sans redéploiement.

## 8. Fichiers prévus (indicatif)

- Serveur : `apps/api/routing/viago_traffic.py` (réception, conversion, agrégation), `viago_traffic_views.py`,
  `test_viago_traffic.py`, modification de `viago_geometry.py` (lecture `edge_speed`), timer systemd d'agrégation.
- Appli : `apps/web/src/app/viago/viago-traffic-probe.ts` (bins, masquage, file locale, envoi), interrupteur dans la fiche
  des réglages, mise à jour de `/confidentialite`.
- Infra : migration SQL du schéma `viago_traffic`, `infra/ops/inspect-traffic.py`, section dans `docs/DEPLOIEMENT.md`.

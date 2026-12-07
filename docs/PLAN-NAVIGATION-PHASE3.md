# Navigation Viago — phase 3 (état et décisions)

## Fait
- **Banc de rejeu** `apps/web/src/app/viago/viago-pipeline-replay.test.ts` : traces GPS simulées (11–60 km/h,
  arrêt à un feu, sortie d'itinéraire, perdu 5 min, dérive à l'arrêt, biais GPS) rejouées dans les briques réelles
  du suivi. Objectifs : verrouillage ≤ 4 s, ≥ 90 % de fixes confirmés, sortie détectée ≤ 10 s, recalcul toutes
  les ~15 s, zéro faux recalcul. Sur l'ancien code (a8a513f) 5 scénarios sur 9 échouent ; sur le code actuel 9/9 passent.
  Lancer : `npx vitest run apps/web/src/app/viago/viago-pipeline-replay.test.ts`.
  Limite : `replay()` recopie les étapes de `page.tsx` ; la modifier si `page.tsx` change.

## Décidé de ne PAS faire avant le test terrain (risque sans mesure)
1. **Appariement probabiliste (HMM / Viterbi)** à la place des seuils : refonte du cœur du suivi. À décider seulement
   si les statistiques terrain montrent encore des fixes hors route alors que l'on roule sur l'itinéraire.
2. **Graphe en mémoire (igraph) ou moteur dédié (Valhalla/OSRM)** : 50–200 ms par calcul au lieu de pgr_dijkstra.
   Nécessite un accès à la base de routage et un banc de comparaison des itinéraires (distance, durée, virages).
   À décider si `rerouteMaxS` terrain dépasse 6 s après la phase 2.
3. **Composantes connexes du graphe** (points isolés → échec rapide) : écriture dans la base de routage, accord requis.

## Critères de décision (diagnostic « GPS » → Copier les statistiques)
| Mesure | Objectif | Si non atteint |
|---|---|---|
| `firstMovingS` | ≤ 5 s | vérifier `spd` (null ?) et l'horodatage des fixes natifs |
| `rerouteMaxS` | ≤ 6 s | point 2 ci-dessus |
| `rerouteOk / rerouteAsked` | ≈ 100 % | journaux `VIAGO_ROUTE_503 fast/full` |
| part `off_route` en roulant sur l'itinéraire | < 5 % | point 1 ci-dessus |

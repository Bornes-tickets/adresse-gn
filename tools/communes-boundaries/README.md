# Contours des communes (geoBoundaries)

Source : geoBoundaries gbOpen, Guinee, niveau ADM3 (sous-prefectures, 340 unites) et ADM2 (prefectures
historiques), d'apres le Programme alimentaire mondial et l'OCHA (HDX, "Guinea - Subnational Administrative
Boundaries", 2021). Licence CC BY 3.0 IGO : la source doit etre citee (pied de page du site).

Les decrets d'aout 2026 (10 regions, 44 prefectures) ne changent pas les limites des communes ; seule la
hierarchie region/prefecture est modifiee. Le rapprochement n'en depend donc pas : le prefixe du code commune
(BFA, KDA, ZKR...) est apparie a la prefecture historique ADM2.

Fichiers :
- `gb_GIN_ADM3.geojson`, `gb_GIN_ADM2.geojson`, `gb_GIN_ADM1.geojson` : donnees telechargees (version simplifiee).
- `match_boundaries.py` : rapprochement commune <-> contour, lecture seule (rapport).
- `apply_boundaries.py` : ecrit les contours (essai a blanc par defaut, `APPLY=1` pour appliquer).
- `apply_reference_points.py` : position de repli (centre de la prefecture) pour les communes sans contour.

Resultat (2 decembre 2026) : 339 communes avec contour, 39 avec position provisoire.
Les scripts s'executent sur le serveur de l'API (Django, PostGIS) ; voir les scripts de deploiement 53 a 55.

# Lecture seule : vitesses de calcul (voiture) par type de route dans le graphe de routage.
from django.db import connections
c = connections['viago_routing'].cursor()
c.execute("""
SELECT w.highway,
       count(*) AS aretes,
       round((sum(e.length_m)/1000.0)::numeric, 0) AS km,
       round(avg(w.car_effective_speed_kmh)::numeric, 1) AS vitesse_moy,
       min(w.car_effective_speed_kmh) AS vmin,
       max(w.car_effective_speed_kmh) AS vmax
FROM maps_routing_stage.routing_edges e
JOIN maps_routing_stage.routing_ways w ON w.way_id = e.way_id
GROUP BY w.highway
ORDER BY sum(e.length_m) DESC
LIMIT 20
""")
print("type de route | aretes | km | vitesse moy | min | max")
for r in c.fetchall():
    print(" | ".join(str(x) for x in r))

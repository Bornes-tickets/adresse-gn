# Lecture seule : decrit le graphe utilise par le service viago-routing (aucun secret affiche).
# Lance via : manage.py shell < inspect-routing-graph.py
from django.db import connections
connection = connections['viago_routing']

def q(sql, args=None):
    with connection.cursor() as c:
        c.execute(sql, args or [])
        return c.fetchall()

print("base :", q("select current_database()")[0][0])
print("-- tables du schema maps_routing_stage")
for name, n in q("select relname, n_live_tup from pg_stat_user_tables where schemaname='maps_routing_stage' order by relname"):
    print(f"  {name}: ~{n}")
for label, sql in [
    ("aretes", "select count(*) from maps_routing_stage.routing_edges"),
    ("voies", "select count(*) from maps_routing_stage.routing_ways"),
    ("ronds-points", "select count(*) from maps_routing_stage.routing_ways where junction in ('roundabout','circular')"),
    ("voies avec maxspeed", "select count(*) from maps_routing_stage.routing_ways where maxspeed is not null"),
    ("voies avec nom", "select count(*) from maps_routing_stage.routing_ways where name is not null"),
]:
    try:
        print(f"{label} :", q(sql)[0][0])
    except Exception as e:
        print(label, "erreur:", type(e).__name__)
print("-- materialization_meta (metadonnees de construction)")
with connection.cursor() as c:
    c.execute("select * from maps_routing_stage.materialization_meta")
    cols = [d[0] for d in c.description]
    for row in c.fetchall():
        for k, v in zip(cols, row):
            print(f"  {k}: {str(v)[:120]}")

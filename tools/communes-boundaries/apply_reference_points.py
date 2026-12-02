"""Position de repli des communes SANS contour : centre de leur prefecture historique (geoBoundaries ADM2).
Le prefixe du code commune est apparie a sa prefecture par vote sur les communes DEJA dotees d'un contour.
Essai a blanc par defaut ; APPLY=1 pour ecrire."""
import django, os, sys, json, re, collections
sys.path.insert(0, "/srv/adresse-gn/app")
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
django.setup()
from django.db import connection, transaction

adm2 = json.load(open("/tmp/gb_GIN_ADM2.geojson"))["features"]
prefix = lambda code: (re.match(r"[A-Za-z]+", code or "") or [""])[0].upper()
APPLY = os.environ.get("APPLY") == "1"
SOURCE = "Centre de la prefecture (geoBoundaries gbOpen GIN ADM2, WFP/OCHA, CC BY 3.0 IGO) - position provisoire"

with transaction.atomic():
    with connection.cursor() as c:
        c.execute(open("/tmp/d55_mig.sql").read())
        c.execute("CREATE TEMP TABLE t2 (name text, g geometry) ON COMMIT DROP")
        for f in adm2:
            c.execute("INSERT INTO t2 VALUES (%s, ST_SetSRID(ST_GeomFromGeoJSON(%s),4326))", [f["properties"]["shapeName"], json.dumps(f["geometry"])])
        # prefixe -> prefecture, d'apres les communes qui ont un contour
        c.execute("""SELECT COALESCE(c.code,''), (SELECT t2.name FROM t2 WHERE ST_Intersects(ST_PointOnSurface(c.boundary::geometry), t2.g) LIMIT 1)
                     FROM public.communes c WHERE c.boundary IS NOT NULL""")
        votes = collections.defaultdict(collections.Counter)
        for code, pref in c.fetchall():
            if pref: votes[prefix(code)][pref] += 1
        pref_map = {p: v.most_common(1)[0][0] for p, v in votes.items()}
        c.execute("SELECT id::text, COALESCE(code,''), name FROM public.communes WHERE is_active IS TRUE AND boundary IS NULL ORDER BY code")
        todo = c.fetchall()
        done = collections.Counter(); unmapped = []; sample = []
        for cid, code, name in todo:
            pref = pref_map.get(prefix(code))
            if not pref:
                unmapped.append((code, name)); continue
            c.execute("""UPDATE public.communes SET reference_point = (SELECT ST_PointOnSurface(g)::geography FROM t2 WHERE name = %s LIMIT 1),
                         reference_source = %s WHERE id = %s AND reference_point IS NULL RETURNING ST_Y(reference_point::geometry), ST_X(reference_point::geometry)""",
                      [pref, SOURCE + " : " + pref, cid])
            row = c.fetchone()
            if row:
                done[pref] += 1
                if len(sample) < 6: sample.append((code, name.replace(chr(10), " "), pref, round(row[0], 4), round(row[1], 4)))
        c.execute("SELECT count(*) FROM public.communes WHERE is_active IS TRUE AND boundary IS NULL AND reference_point IS NULL")
        left = c.fetchone()[0]
        c.execute("""SELECT count(*) FROM public.communes WHERE reference_point IS NOT NULL AND NOT ST_Covers(ST_SetSRID(ST_MakeEnvelope(-15.2, 7.0, -7.6, 12.7), 4326)::geography, reference_point)""")
        outside_gn = c.fetchone()[0]
    print("communes sans contour:", len(todo), "| position de repli posee:", sum(done.values()), "| restent sans position:", left)
    print("par prefecture:", dict(done))
    print("exemples:", sample)
    print("prefixes sans prefecture connue:", unmapped)
    print("positions hors de la Guinee (controle):", outside_gn)
    assert outside_gn == 0
    if not APPLY:
        transaction.set_rollback(True)
        print("ESSAI A BLANC : tout est annule")
print("APPLIQUE" if APPLY else "DRY_OK")

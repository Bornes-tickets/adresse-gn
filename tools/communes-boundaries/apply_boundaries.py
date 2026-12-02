"""Application des contours geoBoundaries ADM3 aux communes (essai a blanc par defaut ; APPLY=1 pour ecrire).
Le prefixe du code commune (BFA, KDA, ZKR...) designe la prefecture historique ; il est apparie aux
prefectures geoBoundaries ADM2 par vote sur les correspondances de nom sans ambiguite. Cela evite toute
dependance a la hierarchie region/prefecture, modifiee par les decrets d'aout 2026."""
import django, os, sys, json, re, unicodedata, collections, difflib, csv
sys.path.insert(0, "/srv/adresse-gn/app")
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
django.setup()
from django.db import connection, transaction

def norm(s):
    t = unicodedata.normalize("NFD", str(s or "").lower())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9]+", "", t)
def strip_centre(s):
    t = unicodedata.normalize("NFD", str(s or "").lower())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return norm(re.sub(r"\b(ctre|centre|center|urbain|urbaine|ville)\b", " ", t))

adm3 = json.load(open("/tmp/gb_GIN_ADM3.geojson"))["features"]
adm2 = json.load(open("/tmp/gb_GIN_ADM2.geojson"))["features"]

# prefecture ADM2 de chaque ADM3 (jointure spatiale PostGIS, tables temporaires, tout est annule)
pref_of = {}
with transaction.atomic():
    with connection.cursor() as c:
        c.execute("CREATE TEMP TABLE t2 (name text, g geometry) ON COMMIT DROP")
        c.execute("CREATE TEMP TABLE t3 (i int, g geometry) ON COMMIT DROP")
        for f in adm2:
            c.execute("INSERT INTO t2 VALUES (%s, ST_SetSRID(ST_GeomFromGeoJSON(%s),4326))", [f["properties"]["shapeName"], json.dumps(f["geometry"])])
        for i, f in enumerate(adm3):
            c.execute("INSERT INTO t3 VALUES (%s, ST_SetSRID(ST_GeomFromGeoJSON(%s),4326))", [i, json.dumps(f["geometry"])])
        c.execute("SELECT t3.i, (SELECT t2.name FROM t2 WHERE ST_Intersects(ST_PointOnSurface(t3.g), t2.g) LIMIT 1) FROM t3")
        pref_of = dict(c.fetchall())
    with connection.cursor() as c:
        c.execute("SELECT id::text, COALESCE(code,''), name FROM public.communes WHERE is_active IS TRUE ORDER BY code")
        comm = c.fetchall()

items = [{"i": i, "name": f["properties"]["shapeName"], "n": norm(f["properties"]["shapeName"]),
          "s": strip_centre(f["properties"]["shapeName"]), "pref": pref_of.get(i)} for i, f in enumerate(adm3)]
by_n = collections.defaultdict(list)
for it in items: by_n[it["n"]].append(it)
prefix = lambda code: (re.match(r"[A-Za-z]+", code) or [""])[0].upper()
db_n = collections.Counter(norm(n) for _, _, n in comm)

result = {}  # commune id -> dict
used = {}    # adm3 index -> commune id
votes = collections.defaultdict(collections.Counter)
for cid, code, name in comm:
    k = norm(name)
    if db_n[k] == 1 and len(by_n.get(k, [])) == 1:
        it = by_n[k][0]
        result[cid] = {"code": code, "name": name, "i": it["i"], "match": it["name"], "method": "nom exact", "status": "auto", "score": 1.0}
        used[it["i"]] = cid
        if it["pref"]: votes[prefix(code)][it["pref"]] += 1
pref_map = {p: v.most_common(1)[0][0] for p, v in votes.items()}
print("prefixes -> prefecture:", len(pref_map), {p: pref_map[p] for p in sorted(pref_map)})

for cid, code, name in comm:
    if cid in result: continue
    pref = pref_map.get(prefix(code))
    cands = [it for it in items if it["i"] not in used and (pref is None or it["pref"] == pref)]
    k, ks = norm(name), strip_centre(name)
    hit = [it for it in cands if it["n"] == k]
    method = "nom + prefecture"
    if not hit:
        hit = [it for it in cands if it["s"] == ks and it["s"]]; method = "chef-lieu (centre)"
    if len(hit) == 1:
        it = hit[0]; result[cid] = {"code": code, "name": name, "i": it["i"], "match": it["name"], "method": method, "status": "auto", "score": 1.0}
        used[it["i"]] = cid; continue
    # approchant : meilleur candidat de la meme prefecture
    scored = sorted(((difflib.SequenceMatcher(None, ks, it["s"]).ratio(), it) for it in cands), key=lambda x: -x[0])
    if scored and scored[0][0] >= 0.8 and (len(scored) == 1 or scored[0][0] - scored[1][0] >= 0.05):
        sc, it = scored[0]
        result[cid] = {"code": code, "name": name, "i": it["i"], "match": it["name"], "method": "approchant", "status": "a verifier", "score": round(sc, 2)}
    else:
        top = ", ".join(f"{it['name']} ({sc:.2f})" for sc, it in scored[:3])
        result[cid] = {"code": code, "name": name, "i": None, "match": "", "method": "aucun", "status": "sans correspondance", "score": 0, "suggestions": top}


MANUAL = {"DBK02": ("Badi", "Dubreka"), "BFA03": ("Koba Tatema", "Boffa"), "KDG05": ("Beindou", "Kissidougou"),
          "LLM08": ("Manda", "Lelouma"), "MLI10": ("Salambande", "Mali")}
by_name = {(it["name"], it["pref"]): it for it in items}
final = {}
for cid, r in result.items():
    if r["status"] in ("auto", "a verifier"):
        final[cid] = (r["i"], r["method"], r["score"])
for cid, code, name in comm:
    if code in MANUAL and cid not in final:
        final[cid] = (by_name[MANUAL[code]]["i"], "manuel", 1.0)
# un contour ne doit servir qu'une commune
owner = collections.defaultdict(list)
for cid, (i, m, s) in final.items(): owner[i].append(cid)
dups = {i: c for i, c in owner.items() if len(c) > 1}
if dups:
    print("CONFLIT : un meme contour est attribue a deux communes (rien n'a ete ecrit) :")
    names = {cid: (code, name.replace(chr(10), " ")) for cid, code, name in comm}
    for i, cids in dups.items():
        print("  contour", adm3[i]["properties"]["shapeName"], "[", pref_of.get(i), "]")
        for cid in cids:
            print("    ->", names[cid], "methode:", final[cid][1], "score:", final[cid][2])
    sys.exit(1)
print("communes avec contour:", len(final), "sur", len(comm), "| a verifier acceptes:", sum(1 for v in final.values() if v[1] == "approchant"))
print("les plus faibles:", [(result[c]["code"], result[c]["name"].replace(chr(10), " "), result[c]["match"], result[c]["score"]) for c, v in final.items() if v[1] == "approchant" and v[2] < 0.86])

APPLY = os.environ.get("APPLY") == "1"
SOURCE = "geoBoundaries gbOpen GIN ADM3 (WFP/OCHA, CC BY 3.0 IGO)"
with transaction.atomic():
    with connection.cursor() as c:
        # 1) colonne : accepte polygones et multipolygones + provenance
        c.execute("ALTER TABLE public.communes ALTER COLUMN boundary TYPE geography(Geometry,4326) USING boundary::geography")
        c.execute("ALTER TABLE public.communes ADD COLUMN IF NOT EXISTS boundary_source text, ADD COLUMN IF NOT EXISTS boundary_updated_at timestamptz")
        # 2) contours
        for cid, (i, m, s) in final.items():
            c.execute(
                "UPDATE public.communes SET boundary = ST_Multi(ST_CollectionExtract(ST_MakeValid(ST_SetSRID(ST_GeomFromGeoJSON(%s),4326)),3))::geography, "
                "boundary_source = %s, boundary_updated_at = now() WHERE id = %s AND boundary IS NULL",
                [json.dumps(adm3[i]["geometry"]), SOURCE + " : " + adm3[i]["properties"]["shapeName"], cid])
            assert c.rowcount == 1, f"commune non mise a jour : {cid}"
        # 3) controles
        c.execute("SELECT count(*), count(*) FILTER (WHERE ST_IsValid(boundary::geometry)), count(*) FILTER (WHERE NOT ST_IsEmpty(boundary::geometry)) FROM public.communes WHERE boundary IS NOT NULL")
        n, valid, nonempty = c.fetchone(); print(f"controle: {n} contours, {valid} valides, {nonempty} non vides")
        assert n == len(final) and valid == n and nonempty == n
        c.execute("""SELECT count(*) FILTER (WHERE ST_Covers(c.boundary, a.location)), count(*) FILTER (WHERE NOT ST_Covers(c.boundary, a.location))
                     FROM public.addresses a JOIN public.communes c ON c.id = a.commune_id WHERE c.boundary IS NOT NULL AND a.location IS NOT NULL""")
        inside, outside = c.fetchone(); print(f"adresses deja localisees : {inside} dans leur contour, {outside} en dehors")
        c.execute("""SELECT a.id::text, c.name, round((ST_Distance(a.location, c.boundary)/1000)::numeric, 1) FROM public.addresses a JOIN public.communes c ON c.id = a.commune_id
                     WHERE c.boundary IS NOT NULL AND a.location IS NOT NULL AND NOT ST_Covers(c.boundary, a.location) ORDER BY 3 DESC LIMIT 10""")
        for row in c.fetchall(): print("  hors contour:", row)
        c.execute("""SELECT round(min(ST_Area(boundary)/1e6)::numeric,1), round(max(ST_Area(boundary)/1e6)::numeric,0) FROM public.communes WHERE boundary IS NOT NULL""")
        print("superficie min/max (km2):", c.fetchone())
        # 4) un point de reference par commune, comme le fera l'attribution sans GPS
        c.execute("SELECT count(*) FROM public.communes WHERE boundary IS NOT NULL AND ST_Covers(boundary, ST_PointOnSurface(boundary::geometry)::geography)")
        print("centres internes calculables:", c.fetchone()[0])
    if not APPLY:
        transaction.set_rollback(True)
        print("ESSAI A BLANC : tout est annule")
print("APPLIQUE" if APPLY else "DRY_OK")

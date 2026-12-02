"""Rapprochement communes (base) <-> sous-prefectures geoBoundaries ADM3. LECTURE SEULE.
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

# conflits : deux communes sur le meme contour
cnt = collections.Counter(r["i"] for r in result.values() if r["i"] is not None and r["status"] != "auto")
for r in result.values():
    if r["i"] is not None and r["status"] == "a verifier" and r["i"] in used and used[r["i"]]:
        r["status"] = "a verifier (contour deja pris)"

st = collections.Counter(r["status"] for r in result.values())
print("RESULTAT:", dict(st), "sur", len(comm))
print("methodes (auto):", dict(collections.Counter(r["method"] for r in result.values() if r["status"] == "auto")))
print("--- A VERIFIER ---")
for r in result.values():
    if r["status"].startswith("a verifier"): print(f"  {r['code']:7} {r['name']!r:24} -> {r['match']!r} ({r['score']}) [{r['status']}]")
print("--- SANS CORRESPONDANCE ---")
for r in result.values():
    if r["status"] == "sans correspondance": print(f"  {r['code']:7} {r['name']!r:24} suggestions: {r.get('suggestions','')}")
unused = [it["name"] + " [" + str(it["pref"]) + "]" for it in items if it["i"] not in used]
print(f"--- CONTOURS NON UTILISES: {len(unused)} sur {len(items)} ---")
print("  ", "; ".join(unused[:60]))
with open("/tmp/match_report.csv", "w", encoding="utf-8-sig", newline="") as fh:
    w = csv.writer(fh, delimiter=";")
    w.writerow(["id", "code", "commune", "contour", "methode", "score", "statut"])
    for cid, r in result.items(): w.writerow([cid, r["code"], r["name"].replace("\n", " "), r["match"], r["method"], r["score"], r["status"]])
json.dump({cid: r["i"] for cid, r in result.items() if r["status"] == "auto"}, open("/tmp/match_auto.json", "w"))
print("DRY_OK")

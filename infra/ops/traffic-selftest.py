"""Auto-test de la chaine des mesures de trafic Viago, SANS telephone. A lancer sur le serveur (lecture du jeton sans l'afficher).
Usage : Get-Content infra\\ops\\traffic-selftest.py -Raw | ssh root@100.84.218.20 "python3 -"
"""
import json
import math
import os
import sqlite3
import urllib.error
import urllib.request

ENV_FILE = "/etc/viago/viago.env"
DB = "/var/lib/viago-traffic/traffic.sqlite"
ROUTING = "http://127.0.0.1:18765"
WEB = "http://127.0.0.1:3107"

env = {}
with open(ENV_FILE) as fh:
    for line in fh:
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip().strip('"').strip("'")
token = env.get("VIAGO_STAGING_BEARER_TOKEN", "")
print("Jeton present :", "oui" if token else "NON")
print("VIAGO_TRAFFIC_DB (env) :", env.get("VIAGO_TRAFFIC_DB", "ABSENT"))


def post(url, body, headers, timeout=60):
    data = json.dumps(body).encode()
    req = urllib.request.Request(url, data=data, method="POST", headers={"Content-Type": "application/json", **headers})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()
    except Exception as exc:  # noqa: BLE001
        return "ERREUR %s" % type(exc).__name__, str(exc).encode()


def count():
    if not os.path.exists(DB):
        return None
    c = sqlite3.connect("file:%s?mode=ro" % DB, uri=True)
    try:
        return c.execute("select count(*), coalesce(sum(n),0) from typical").fetchone()
    finally:
        c.close()


print("\n1) Etat avant :", count() or "fichier absent")

# Un trajet reel dans Conakry pour obtenir des points SUR la route.
auth = {"Authorization": "Bearer " + token, "X-Forwarded-Proto": "https"}
status, body = post(ROUTING + "/viago-staging/api/route/", {
    "profile": "car", "start_latitude": 9.5092, "start_longitude": -13.7122,
    "end_latitude": 9.5370, "end_longitude": -13.6785}, auth)
print("2) Calcul d'un trajet test :", status)
if status != 200:
    print("   -> le service de routage ne repond pas correctement :", body[:200])
    raise SystemExit(1)
coords = json.loads(body)["geometry"]["coordinates"]
samples = []
for frac in (0.2, 0.35, 0.5, 0.65, 0.8):
    i = min(len(coords) - 2, int(len(coords) * frac))
    (lng1, lat1), (lng2, lat2) = coords[i][:2], coords[i + 1][:2]
    hdg = (math.degrees(math.atan2((lng2 - lng1) * math.cos(math.radians(lat1)), lat2 - lat1)) + 360) % 360
    samples.append({"lng": round(lng1, 5), "lat": round(lat1, 5), "kmh": 14, "hdg": round(hdg)})
print("   %d points de test sur la route" % len(samples))

# 3) Directement au service de routage (teste : rattachement aux routes + ecriture du fichier).
status, body = post(ROUTING + "/viago-staging/api/traffic/", {"profile": "car", "samples": samples}, auth)
print("3) Envoi direct au service de routage :", status, "(attendu 204)")
print("   Etat apres :", count() or "fichier absent")

# 4) Par le serveur web (teste en plus le relais de l'application).
status, body = post(WEB + "/viago-mobile/api/traffic", {"profile": "car", "samples": samples}, {})
print("4) Envoi par le serveur web :", status, "(attendu 204)")
print("   Etat apres :", count() or "fichier absent")

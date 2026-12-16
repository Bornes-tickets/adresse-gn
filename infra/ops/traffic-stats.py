"""Etat des mesures de trafic Viago (lecture seule). Usage : Get-Content infra\\ops\\traffic-stats.py -Raw | ssh root@... "python3 -" """
import os
import sqlite3

path = "/var/lib/viago-traffic/traffic.sqlite"
if not os.path.exists(path):
    print("Aucun fichier de mesures pour l'instant :", path)
    raise SystemExit(0)
c = sqlite3.connect("file:%s?mode=ro" % path, uri=True)
n_typ, n_mes = c.execute("select count(*), coalesce(sum(n),0) from typical").fetchone()
n_live, n_live_mes = c.execute("select count(*), coalesce(sum(n),0) from live").fetchone()
print("Troncons mesures (profil horaire) :", n_typ, "| mesures cumulees :", n_mes)
print("Direct (2 dernieres heures)       :", n_live, "lignes | mesures :", n_live_mes)
print("Taille du fichier :", os.path.getsize(path), "octets")

# A executer sur le VPS : ajoute les taux de limitation manquants (trafic) et passe le trajet a 120/min.
import shutil, subprocess, sys
P = "/srv/viago/app/config/settings_viago_vps.py"
src = open(P, encoding="utf-8").read()
if "viago_traffic_probe" in src:
    print("Deja a jour : rien a faire.")
    sys.exit(0)
old = '"viago_staging_route": "30/min",'
if old not in src:
    print("Ligne attendue introuvable : aucune modification.")
    sys.exit(1)
shutil.copy(P, P + ".bak_before_traffic")
new = ('"viago_staging_route": "120/min",\n'
       '        "viago_traffic_probe": "60/min",\n'
       '        "viago_traffic_map": "60/min",')
open(P, "w", encoding="utf-8").write(src.replace(old, new))
print("Fichier modifie (sauvegarde : settings_viago_vps.py.bak_before_traffic)")
subprocess.run(["systemctl", "restart", "viago-routing"], check=True)
print("Service redemarre :", subprocess.run(["systemctl", "is-active", "viago-routing"],
      capture_output=True, text=True).stdout.strip())

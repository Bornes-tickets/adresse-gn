"""Cree une demande d'installation de TEST, sans commande client (phase de test uniquement).

La demande a l'origine « internal », elle est soumise puis approuvee ; sa tache d'installation apparait
alors « en attente » dans Superviseur > Balises disponibles > Affecter. La categorie et la commune sont
prises sur une balise de stock disponible, pour que l'affectation soit compatible.

Lancement (sur le serveur, voir la commande dans l'aide du depot) :
    manage.py shell -c "exec(open('scripts/create_test_installation_request.py').read())"
Option : definir TEST_COMMUNE_CODE (ex. CKY10) pour choisir la commune ; sinon la premiere balise disponible.
"""
import os

from django.db import connection

from backoffice.generic_installation_requests import (
    approve_installation_request,
    create_installation_request,
    submit_installation_request,
)


def _one(sql, params=None):
    with connection.cursor() as cursor:
        cursor.execute(sql, params or [])
        return cursor.fetchone()


actor = _one(
    "SELECT id FROM public.profiles WHERE role IN ('admin', 'supervisor') "
    "ORDER BY (role = 'admin') DESC LIMIT 1"
)
if actor is None:
    raise SystemExit("ECHEC : aucun profil admin ou superviseur trouve.")
actor_id = str(actor[0])

commune_code = os.environ.get("TEST_COMMUNE_CODE")
beacon = _one(
    """
    SELECT b.category, c.id, c.code
    FROM public.beacons b
    JOIN public.communes c ON c.code = b.commune_code_at_issue
    WHERE b.status = 'available' AND b.numbering_version = 'v1'
      AND b.lot_id IS NOT NULL AND b.assigned_agent_id IS NULL
      AND (%s::text IS NULL OR c.code = %s::text)
    LIMIT 1
    """,
    [commune_code, commune_code],
)
if beacon is None:
    raise SystemExit("ECHEC : aucune balise de stock disponible (V1, avec lot).")
category, commune_id, code = beacon[0], str(beacon[1]), beacon[2]

created = create_installation_request(
    actor_id=actor_id,
    source_type="internal",
    title="TEST - installation sans commande client",
    category=category,
    quantity=1,
    commune_id=commune_id,
    priority="normal",
    reason="Test interne : affecter une balise a un agent sans passer par une commande client.",
    beneficiary_name="Test interne",
)
request_id = created["request_id"]
submit_installation_request(request_id=request_id, actor_id=actor_id)
approved = approve_installation_request(request_id=request_id, actor_id=actor_id)

print("OK demande", created["reference"], "categorie", category, "commune", code)
print("   taches creees :", approved.get("task_ids"))
print("   -> Superviseur > Balises disponibles > Affecter : choisir une balise", category, code)

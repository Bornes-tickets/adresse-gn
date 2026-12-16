"""Limitation de debit par utilisateur pour les routes Viago du VPS.

Les telephones passent par le serveur web, donc le service de routage voit toujours 127.0.0.1 :
sans cle propre, tous les utilisateurs partageaient un seul compteur. Le serveur web envoie ici une
empreinte irreversible (jamais l'adresse IP) dans X-Viago-Client ; elle sert de cle de compteur.
Sans empreinte valide, on retombe sur l'adresse de l'appelant (comportement precedent).
"""
from __future__ import annotations

import re

from rest_framework.throttling import ScopedRateThrottle

_CLIENT_KEY = re.compile(r"[0-9a-f]{24}")


class ClientScopedRateThrottle(ScopedRateThrottle):
    def get_cache_key(self, request, view):
        client = request.META.get("HTTP_X_VIAGO_CLIENT", "")
        ident = client if _CLIENT_KEY.fullmatch(client) else self.get_ident(request)
        return self.cache_format % {"scope": self.scope, "ident": ident}

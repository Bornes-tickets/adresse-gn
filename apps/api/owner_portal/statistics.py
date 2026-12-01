"""Statistiques de consultation du proprietaire : recherches et itineraires par adresse et par jour.

Fenetre : 30 jours pour tous ; 90 jours et export CSV avec la capacite ADVANCED_STATISTICS (Pro Plus, Multi-sites).
Vue consolidee de plusieurs lieux : capacite MULTI_SITE_MANAGEMENT. Seules les adresses du proprietaire sont lues."""
from __future__ import annotations

import csv
import io
from datetime import timedelta
from typing import Any

from django.db import connection
from django.utils import timezone

from addresses.establishments import resolve_address_capabilities
from entitlements import ADVANCED_STATISTICS, MULTI_SITE_MANAGEMENT

BASE_DAYS = 30
ADVANCED_DAYS = 90


def owner_statistics(user_id: str, days: int | None = None) -> dict[str, Any]:
    now = timezone.now()
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT a.id::text, a.beacon_id::text, COALESCE(b.public_number, '—'),
                   COALESCE(NULLIF(e.business_name, ''), NULLIF(a.name, ''), b.public_number, 'Adresse')
            FROM public.addresses a
            LEFT JOIN public.beacons b ON b.id = a.beacon_id
            LEFT JOIN public.establishments e ON e.address_id = a.id
            WHERE a.owner_id = %s AND a.beacon_id IS NOT NULL
            ORDER BY a.created_at DESC
            """,
            [user_id],
        )
        rows = cursor.fetchall()
        caps = {r[0]: set(resolve_address_capabilities(cursor, r[0])) for r in rows}

    advanced = any(ADVANCED_STATISTICS in c for c in caps.values())
    multi = any(MULTI_SITE_MANAGEMENT in c for c in caps.values())
    max_days = ADVANCED_DAYS if advanced else BASE_DAYS
    window = min(days or BASE_DAYS, max_days)
    window = ADVANCED_DAYS if window > BASE_DAYS else BASE_DAYS
    window = min(window, max_days)
    since = now - timedelta(days=window)

    out: dict[str, Any] = {
        "window_days": window, "max_days": max_days, "can_export": advanced, "multi_site": multi,
        "totals": {"searches": 0, "routes": 0}, "addresses": [], "daily": [],
    }
    if not rows:
        return out

    beacon_ids = [r[1] for r in rows]
    ph = ",".join(["%s"] * len(beacon_ids))
    with connection.cursor() as cursor:
        cursor.execute(
            f"SELECT beacon_id_found::text, (created_at AT TIME ZONE 'UTC')::date, count(*) FROM public.search_logs "
            f"WHERE beacon_id_found IN ({ph}) AND created_at >= %s GROUP BY 1, 2",
            [*beacon_ids, since],
        )
        searches = cursor.fetchall()
        cursor.execute(
            f"SELECT beacon_id::text, (launched_at AT TIME ZONE 'UTC')::date, count(*) FROM public.route_logs "
            f"WHERE beacon_id IN ({ph}) AND launched_at >= %s GROUP BY 1, 2",
            [*beacon_ids, since],
        )
        routes = cursor.fetchall()

    by_addr = {r[1]: {"address_id": r[0], "beacon_number": r[2], "name": r[3], "searches": 0, "routes": 0} for r in rows}
    daily: dict[str, dict[str, int]] = {}
    for kind, data in (("searches", searches), ("routes", routes)):
        for beacon, day, n in data:
            by_addr[beacon][kind] += int(n)
            d = daily.setdefault(day.isoformat(), {"searches": 0, "routes": 0})
            d[kind] += int(n)
    out["addresses"] = sorted(by_addr.values(), key=lambda a: a["searches"] + a["routes"], reverse=True)
    out["totals"] = {
        "searches": sum(a["searches"] for a in by_addr.values()),
        "routes": sum(a["routes"] for a in by_addr.values()),
    }
    start = (now - timedelta(days=window - 1)).date()
    out["daily"] = [
        {"date": (start + timedelta(days=i)).isoformat(),
         **daily.get((start + timedelta(days=i)).isoformat(), {"searches": 0, "routes": 0})}
        for i in range(window)
    ]
    return out


def statistics_csv(stats: dict[str, Any]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";")
    w.writerow(["Adresse", "Numéro", f"Recherches ({stats['window_days']} j)", f"Itinéraires ({stats['window_days']} j)"])
    for a in stats["addresses"]:
        w.writerow([a["name"], a["beacon_number"], a["searches"], a["routes"]])
    w.writerow(["TOTAL", "", stats["totals"]["searches"], stats["totals"]["routes"]])
    w.writerow([])
    w.writerow(["Date", "Recherches", "Itinéraires"])
    for d in stats["daily"]:
        w.writerow([d["date"], d["searches"], d["routes"]])
    return "﻿" + buf.getvalue()

"""Prediction de trafic Viago, phase 1 : profils horaires ESTIMES (aucune donnee utilisateur).

Heure locale de Conakry = UTC. Un « indice de congestion » de 0 (fluide) a 1 (pointe) est lu dans une courbe
par jour de semaine, puis converti en facteur de duree selon le profil (voiture, moto). La phase 2 remplacera
progressivement ces profils par des vitesses reelles mesurees (anonymes, avec consentement).

Reglages (variables d'environnement, tous facultatifs) :
  VIAGO_RUSH_HOUR=0          coupe toute majoration (compatibilite avec l'ancien reglage)
  VIAGO_TRAFFIC=0            idem (nouveau nom)
  VIAGO_TRAFFIC_INTENSITY    1.0 par defaut ; 0.5 = pointes deux fois plus legeres, 1.5 = plus lourdes (0-2)
"""
from __future__ import annotations

import math
import os
from datetime import datetime, timedelta, timezone

# Facteur de duree maximal (a l'indice 1.0) par profil. Identique a l'ancien RUSH_FACTOR.
MAX_FACTOR = {"car": 1.35, "motorcycle": 1.15}

# Au-dela de cette vitesse de base (km/h), la route est une voie rapide : pas de majoration.
FAST_ROAD_KMH = 70.0

# (heure, indice) : interpolation lineaire. Heures en heures decimales (16.5 = 16 h 30).
_WEEKDAY = (
    (0.0, 0.0), (6.0, 0.0), (7.0, 0.6), (7.5, 0.9), (8.0, 1.0), (9.0, 1.0), (10.0, 0.5), (11.0, 0.0),
    (16.0, 0.0), (16.5, 0.5), (17.5, 1.0), (19.0, 1.0), (20.0, 0.5), (21.0, 0.0), (24.0, 0.0),
)
# Vendredi : meme courbe + pointe de la priere de midi.
_FRIDAY_EXTRA = ((12.0, 0.0), (12.5, 0.5), (13.5, 0.5), (14.5, 0.0))
# Samedi : marches et deplacements de fin de journee, plus calme que la semaine.
_SATURDAY = (
    (0.0, 0.0), (9.0, 0.0), (10.0, 0.3), (12.0, 0.3), (13.0, 0.0), (16.0, 0.0), (17.0, 0.45), (19.0, 0.45),
    (20.0, 0.0), (24.0, 0.0),
)
# Dimanche : tres peu de congestion.
_SUNDAY = ((0.0, 0.0), (10.0, 0.0), (11.0, 0.2), (13.0, 0.2), (14.0, 0.0), (17.0, 0.0), (18.0, 0.25), (19.5, 0.25),
           (20.5, 0.0), (24.0, 0.0))

LEVELS = (("fluide", 0.25), ("dense", 0.65), ("tres_dense", 1.01))
LEVEL_LABELS = {"fluide": "Trafic fluide", "dense": "Trafic dense", "tres_dense": "Trafic très dense"}


def _enabled() -> bool:
    for name in ("VIAGO_RUSH_HOUR", "VIAGO_TRAFFIC"):
        if os.environ.get(name, "1").strip().lower() in ("0", "false", "off"):
            return False
    return True


def _intensity() -> float:
    try:
        value = float(os.environ.get("VIAGO_TRAFFIC_INTENSITY", "1"))
        return value if 0.0 <= value <= 2.0 else 1.0
    except (TypeError, ValueError):
        return 1.0


def _interp(points, hour: float) -> float:
    for (h0, v0), (h1, v1) in zip(points, points[1:]):
        if h0 <= hour <= h1:
            if h1 == h0:
                return v1
            return v0 + (v1 - v0) * (hour - h0) / (h1 - h0)
    return 0.0


def _utc(moment: datetime | None) -> datetime:
    moment = moment or datetime.now(timezone.utc)
    return moment.replace(tzinfo=timezone.utc) if moment.tzinfo is None else moment.astimezone(timezone.utc)


def congestion_index(moment: datetime | None = None) -> float:
    """Indice 0..1 de congestion attendue a ce moment (jour de semaine + heure UTC = Conakry)."""
    moment = _utc(moment)
    hour = moment.hour + moment.minute / 60.0
    weekday = moment.weekday()  # 0 = lundi
    if weekday == 5:
        index = _interp(_SATURDAY, hour)
    elif weekday == 6:
        index = _interp(_SUNDAY, hour)
    else:
        index = _interp(_WEEKDAY, hour)
        if weekday == 4:
            index = max(index, _interp(_FRIDAY_EXTRA, hour))
    return max(0.0, min(1.0, index))


def traffic_factor(profile: str, speed_kmh, now: datetime | None = None) -> float:
    """Facteur multiplicatif de duree (>= 1.0). Voies rapides, pietons et vitesses inconnues : 1.0."""
    if not _enabled():
        return 1.0
    if speed_kmh is None or not math.isfinite(speed_kmh) or speed_kmh > FAST_ROAD_KMH:
        return 1.0
    top = MAX_FACTOR.get(profile)
    if top is None:
        return 1.0
    scale = min(1.0, congestion_index(now) * _intensity())
    return top if scale >= 1.0 else 1.0 + (top - 1.0) * scale


def level_for(index: float) -> str:
    for name, limit in LEVELS:
        if index < limit:
            return name
    return LEVELS[-1][0]


def level_for_ratio(ratio: float) -> str:
    """Niveau a partir du retard mesure/estime (retard / duree sans trafic)."""
    if ratio < 0.08:
        return "fluide"
    if ratio < 0.22:
        return "dense"
    return "tres_dense"


def _reference_factor(profile: str, moment: datetime) -> float:
    return traffic_factor(profile, 30.0, moment)


def best_departure(profile: str, free_flow_s: float, now: datetime | None = None,
                   horizon_min: int = 90, min_saving_s: float = 300.0):
    """Depart moins charge dans les 90 prochaines minutes, ou None si le trajet ne gagne pas au moins 5 min.

    Information seulement : le gain porte sur la DUREE du trajet, pas sur l'heure d'arrivee."""
    top = MAX_FACTOR.get(profile)
    if top is None or not _enabled() or free_flow_s <= 0:
        return None
    moment = _utc(now)
    f_now = _reference_factor(profile, moment)
    best = None
    for minutes in range(15, horizon_min + 1, 15):
        later = moment + timedelta(minutes=minutes)
        saving = free_flow_s * (f_now - _reference_factor(profile, later)) - 0.0
        if saving >= min_saving_s and (best is None or saving > best[1] + 1.0):
            best = (minutes, saving, later)
    if best is None:
        return None
    minutes, saving, later = best
    return {"depart_in_min": minutes, "depart_at": later.strftime("%H:%M"), "saves_min": int(round(saving / 60.0))}


MIN_REAL_COVERAGE = 0.2   # part minimale du trajet couverte par des mesures reelles


def summarize(profile: str, duration_s: float | None, free_flow_s: float | None,
              now: datetime | None = None, real: tuple[int, int] | None = None) -> dict | None:
    """Resume de trafic a joindre a la reponse d'itineraire (None pour les pietons ou si desactive)."""
    if profile not in MAX_FACTOR or not _enabled() or duration_s is None:
        return None
    moment = _utc(now)
    index = min(1.0, congestion_index(moment) * _intensity())
    free = free_flow_s if free_flow_s is not None and free_flow_s > 0 else duration_s
    delay = max(0.0, duration_s - free)
    coverage = (real[0] / real[1]) if real and real[1] else 0.0
    measured = coverage >= MIN_REAL_COVERAGE
    level = level_for_ratio(delay / free) if measured else level_for(index)
    out = {
        "level": level,
        "label": LEVEL_LABELS[level],
        "index": round(index, 2),
        "delay_s": int(round(delay)),
        "free_flow_s": int(round(free)),
        "source": "measured" if measured else "profile_estimate",
        "coverage": round(coverage, 2),
    }
    tip = best_departure(profile, free, moment)
    if tip:
        out["best_departure"] = tip
    return out

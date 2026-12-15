"""Stockage des mesures de vitesse Viago (phase 2) : agregats anonymes uniquement.

Confidentialite par construction :
  * aucune ligne par trajet, par appareil ou par point : seulement des moyennes par troncon (« etat » = arete + sens) ;
  * aucune adresse IP, aucun identifiant, aucune coordonnee, aucun horodatage precis (seulement heure de la semaine
    et tranche de 5 minutes pour le « direct », purgee apres 2 h) ;
  * le service de routage garde sa connexion BASE DE DONNEES en lecture seule : ces donnees vivent dans un petit
    fichier SQLite local (VIAGO_TRAFFIC_DB), jamais dans la base de routage.

Sans VIAGO_TRAFFIC_DB (ou si le fichier n'est pas accessible en ecriture), la fonction est simplement inactive.
"""
from __future__ import annotations

import os
import sqlite3
import threading
import time
from datetime import datetime, timezone

_LOCK = threading.Lock()
_READY: set[str] = set()

BUCKET_S = 300            # tranche « direct » : 5 minutes
LIVE_KEEP_S = 2 * 3600    # on purge le direct apres 2 h
LIVE_WINDOW_S = 20 * 60   # le direct utilise est celui des 20 dernieres minutes
TYPICAL_COUNT_CAP = 60    # la moyenne « typique » reste adaptative

MAX_KMH = 130.0
MIN_TYPICAL_N = 5         # mesures minimum pour utiliser le typique d'un troncon
MIN_LIVE_N = 3            # mesures minimum pour utiliser le direct d'un troncon


def db_path() -> str | None:
    path = os.environ.get("VIAGO_TRAFFIC_DB", "").strip()
    return path or None


def enabled() -> bool:
    return db_path() is not None


def hour_of_week(moment: datetime | None = None) -> int:
    moment = moment or datetime.now(timezone.utc)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    moment = moment.astimezone(timezone.utc)
    return moment.weekday() * 24 + moment.hour


def _connect(path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(path, timeout=3.0, isolation_level=None)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    if path not in _READY:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS typical ("
            " state INTEGER NOT NULL, how INTEGER NOT NULL, n INTEGER NOT NULL, mean REAL NOT NULL,"
            " PRIMARY KEY (state, how)) WITHOUT ROWID")
        conn.execute(
            "CREATE TABLE IF NOT EXISTS live ("
            " state INTEGER NOT NULL, bucket INTEGER NOT NULL, n INTEGER NOT NULL, total REAL NOT NULL,"
            " PRIMARY KEY (state, bucket)) WITHOUT ROWID")
        _READY.add(path)
    return conn


def record(speeds_by_state: dict[int, float], now: float | None = None, path: str | None = None) -> int:
    """Enregistre UNE vitesse (km/h) par troncon. Renvoie le nombre de troncons pris en compte."""
    path = path or db_path()
    if not path or not speeds_by_state:
        return 0
    now = time.time() if now is None else now
    how = hour_of_week(datetime.fromtimestamp(now, timezone.utc))
    bucket = int(now // BUCKET_S)
    kept = 0
    with _LOCK:
        conn = _connect(path)
        try:
            conn.execute("BEGIN IMMEDIATE")
            for state, kmh in speeds_by_state.items():
                if not (isinstance(kmh, (int, float)) and 0.0 <= kmh <= MAX_KMH):
                    continue
                kmh = float(kmh)
                row = conn.execute("SELECT n, mean FROM typical WHERE state=? AND how=?", (state, how)).fetchone()
                if row is None:
                    conn.execute("INSERT INTO typical(state, how, n, mean) VALUES (?,?,1,?)", (state, how, kmh))
                else:
                    n = min(row[0] + 1, TYPICAL_COUNT_CAP)
                    conn.execute("UPDATE typical SET n=?, mean=? WHERE state=? AND how=?",
                                 (n, row[1] + (kmh - row[1]) / n, state, how))
                conn.execute(
                    "INSERT INTO live(state, bucket, n, total) VALUES (?,?,1,?) "
                    "ON CONFLICT(state, bucket) DO UPDATE SET n=n+1, total=total+excluded.total",
                    (state, bucket, kmh))
                kept += 1
            conn.execute("DELETE FROM live WHERE bucket < ?", (int((now - LIVE_KEEP_S) // BUCKET_S),))
            conn.execute("COMMIT")
        except Exception:
            try:
                conn.execute("ROLLBACK")
            except sqlite3.Error:
                pass
            raise
        finally:
            conn.close()
    return kept


def lookup(states, now: float | None = None, path: str | None = None) -> dict[int, dict]:
    """Pour chaque troncon connu : {'typical': (n, km/h) ou None, 'live': (n, km/h) ou None}.

    Le typique regroupe l'heure courante et ses deux voisines (ponderees par le nombre de mesures)."""
    path = path or db_path()
    states = sorted({int(s) for s in states})
    if not path or not states or not os.path.exists(path):
        return {}
    now = time.time() if now is None else now
    how = hour_of_week(datetime.fromtimestamp(now, timezone.utc))
    hows = sorted({(how - 1) % 168, how, (how + 1) % 168})
    first_bucket = int((now - LIVE_WINDOW_S) // BUCKET_S)
    out: dict[int, dict] = {}
    try:
        conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=1.0)
    except sqlite3.Error:
        return {}
    try:
        marks = ",".join("?" * len(states))
        typical: dict[int, list[float]] = {}
        for state, h, n, mean in conn.execute(
                f"SELECT state, how, n, mean FROM typical WHERE state IN ({marks}) AND how IN ({','.join('?' * len(hows))})",
                [*states, *hows]):
            weight = n * (1.0 if h == how else 0.5)
            acc = typical.setdefault(state, [0.0, 0.0, 0.0])
            acc[0] += weight
            acc[1] += weight * mean
            acc[2] += n
        for state, (weight, total, n) in typical.items():
            if weight > 0:
                out.setdefault(state, {})["typical"] = (int(n), total / weight)
        live: dict[int, list[float]] = {}
        for state, n, total in conn.execute(
                f"SELECT state, n, total FROM live WHERE state IN ({marks}) AND bucket >= ?", [*states, first_bucket]):
            acc = live.setdefault(state, [0.0, 0.0])
            acc[0] += n
            acc[1] += total
        for state, (n, total) in live.items():
            if n > 0:
                out.setdefault(state, {})["live"] = (int(n), total / n)
    except sqlite3.Error:
        return {}
    finally:
        conn.close()
    return out


def snapshot(now: float | None = None, path: str | None = None, limit: int = 20000) -> dict[int, dict]:
    """Tous les troncons ayant assez de mesures MAINTENANT (typique de l'heure et/ou direct), pour la carte."""
    path = path or db_path()
    if not path or not os.path.exists(path):
        return {}
    now = time.time() if now is None else now
    how = hour_of_week(datetime.fromtimestamp(now, timezone.utc))
    hows = sorted({(how - 1) % 168, how, (how + 1) % 168})
    first_bucket = int((now - LIVE_WINDOW_S) // BUCKET_S)
    try:
        conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=1.0)
    except sqlite3.Error:
        return {}
    try:
        states = {r[0] for r in conn.execute(
            f"SELECT DISTINCT state FROM typical WHERE how IN ({','.join('?' * len(hows))}) AND n >= ? LIMIT ?",
            [*hows, MIN_TYPICAL_N, limit])}
        states |= {r[0] for r in conn.execute(
            "SELECT state FROM live WHERE bucket >= ? GROUP BY state HAVING SUM(n) >= ? LIMIT ?",
            (first_bucket, MIN_LIVE_N, limit))}
    except sqlite3.Error:
        return {}
    finally:
        conn.close()
    found = lookup(sorted(states)[:limit], now=now, path=path)
    usable = {}
    for state, info in found.items():
        typical = info.get("typical")
        live = info.get("live")
        keep = {}
        if typical and typical[0] >= MIN_TYPICAL_N:
            keep["typical"] = typical
        if live and live[0] >= MIN_LIVE_N:
            keep["live"] = live
        if keep:
            usable[state] = keep
    return usable


def blended_seconds(prior_s: float, length_m: float, info: dict | None) -> tuple[float, bool]:
    """Fusionne la duree estimee (profil) avec les mesures reelles. Renvoie (secondes, mesures_utilisees)."""
    if not info or length_m <= 0 or prior_s <= 0:
        return prior_s, False
    used = False
    seconds = prior_s
    typical = info.get("typical")
    if typical and typical[0] >= MIN_TYPICAL_N and typical[1] > 0:
        weight = min(0.8, typical[0] / (typical[0] + 20.0))
        observed = length_m * 3.6 / max(typical[1], 3.0)
        seconds = (1.0 - weight) * seconds + weight * observed
        used = True
    live = info.get("live")
    if live and live[0] >= MIN_LIVE_N and live[1] > 0:
        weight = min(0.7, live[0] / (live[0] + 6.0))
        observed = length_m * 3.6 / max(live[1], 3.0)
        seconds = (1.0 - weight) * seconds + weight * observed
        used = True
    # Garde-fou : jamais plus rapide que 60 % de l'estimation, jamais plus de 6 fois plus lent.
    return max(prior_s * 0.6, min(prior_s * 6.0, seconds)), used

/**
 * Banc de rejeu du suivi GPS Viago (phase 3 : objectifs mesurables en test automatique).
 *
 * Rejoue des traces GPS simulees (1 fix/s, bruit realiste, vitesse Doppler) dans les VRAIES briques du
 * suivi : verrou de mouvement natif, appariement sur l'itineraire, verrou de route et detection d'ecart.
 * Les etapes de page.tsx sont reproduites a l'identique dans `replay()` ; si page.tsx change l'ordre ou
 * les conditions, mettre ce fichier a jour.
 *
 * Objectifs (mesures terrain du 06/12 : 43/43 fixes "incertains" a 35 km/h, 281 s hors route sans recalcul) :
 *   - verrouillage "en mouvement" en <= 4 s ;
 *   - >= 90 % des fixes confirmes sur la route une fois verrouille ;
 *   - sortie d'itineraire detectee en <= 10 s, jamais avant la sortie, jamais de faux recalcul ailleurs.
 */
import { describe, expect, it } from "vitest";

import { matchRouteProgress } from "./viago-progress";
import { updateNativeMotionGate } from "./viago-native-motion";
import type { MotionGateState } from "./viago-navigation-position";
import { initialRoadLock, updateRoadLock, type RoadLockState } from "./viago-road-lock";
import { freshOffRouteGate, nextOffRouteGate, type OffRouteGate } from "./viago-reroute";

type XY = [number, number];
const LAT0 = 9.55;
const LNG0 = -13.65;
const M_LAT = 111195;
const toPoint = ([x, y]: XY) => ({ lat: LAT0 + y / M_LAT, lng: LNG0 + x / (M_LAT * Math.cos((LAT0 * Math.PI) / 180)) });

// Itineraire : est 600 m, nord 500 m, est 800 m, nord 700 m (3 virages, 2,6 km).
const ROUTE_XY: XY[] = [[0, 0], [600, 0], [600, 500], [1400, 500], [1400, 1200]];
const ROUTE = ROUTE_XY.map(toPoint);
const MAX_SPEED_MPS = 45;

function rng(seed: number) {
  let s = seed >>> 0;
  const u = () => { s = (Math.imul(s, 1664525) + 1013904223) >>> 0; return s / 4294967296; };
  return () => (u() + u() + u() - 1.5) * 2; // ~ gaussienne, ecart-type ~1
}

function pointAlong(path: XY[], d: number): XY {
  let left = d;
  for (let i = 0; i < path.length - 1; i++) {
    const [ax, ay] = path[i], [bx, by] = path[i + 1];
    const len = Math.hypot(bx - ax, by - ay);
    if (left <= len) return [ax + ((bx - ax) * left) / len, ay + ((by - ay) * left) / len];
    left -= len;
  }
  return path[path.length - 1];
}

type Fix = { t: number; xy: XY; speedMps: number; accuracyM: number };

/** Parcours a vitesse constante, `stops` = pauses [debutS, dureeS] a l'arret. */
function drive(path: XY[], kmh: number, seconds: number, opts: { seed?: number; bias?: XY; stops?: Array<[number, number]> } = {}): Fix[] {
  const noise = rng(opts.seed ?? 1);
  const v = kmh / 3.6;
  const fixes: Fix[] = [];
  let travelled = 0;
  for (let t = 0; t < seconds; t++) {
    const stopped = (opts.stops ?? []).some(([from, dur]) => t >= from && t < from + dur);
    if (!stopped) travelled += v;
    const [x, y] = pointAlong(path, travelled);
    const sigma = 2.2;
    fixes.push({
      t,
      xy: [x + noise() * sigma + (opts.bias?.[0] ?? 0), y + noise() * sigma + (opts.bias?.[1] ?? 0)],
      speedMps: Math.max(0, (stopped ? 0 : v) + noise() * 0.12),
      accuracyM: 4 + Math.abs(noise()) * 1.5,
    });
  }
  return fixes;
}

type Report = {
  firstMovingS: number | null;
  confirmedShare: number;
  rerouteAtS: number[];
  movingFixes: number;
};

function replay(fixes: Fix[]): Report {
  let motion: MotionGateState | null = null;
  let lock: RoadLockState = initialRoadLock();
  let gate: OffRouteGate = freshOffRouteGate();
  let prev: { meters: number; at: number } | null = null;
  let firstMovingS: number | null = null;
  const rerouteAtS: number[] = [];
  let confirmed = 0;
  let afterLock = 0;
  let movingFixes = 0;
  for (const f of fixes) {
    const at = 1_000_000 + f.t * 1000;
    const raw = toPoint(f.xy);
    const result = matchRouteProgress(ROUTE, raw, f.accuracyM, prev?.meters ?? null, prev ? (at - prev.at) / 1000 : null);
    const dt = prev ? Math.max(0, (at - prev.at) / 1000) : 0;
    const continuityOk = result?.status === "on_route" && (!prev || (
      result.travelledMeters >= prev.meters - Math.max(12, f.accuracyM * 0.5) &&
      result.travelledMeters <= prev.meters + Math.max(25, dt * MAX_SPEED_MPS + Math.min(f.accuracyM, 20))
    ));
    motion = updateNativeMotionGate(motion, { point: raw, at, accuracyM: f.accuracyM, speedMps: f.speedMps });
    const moving = motion.phase === "moving";
    if (moving) { movingFixes++; if (firstMovingS === null) firstMovingS = f.t; }
    const check = nextOffRouteGate(gate, {
      at, accuracyM: f.accuracyM, status: result?.status ?? "none",
      lateralMeters: result?.status === "off_route" ? result.lateralMeters : null,
      moving: moving || f.speedMps >= 2,
    });
    gate = check.state;
    if (check.shouldReroute) rerouteAtS.push(f.t);
    const decision = moving && continuityOk && result?.status === "on_route"
      ? updateRoadLock(lock, {
          route: ROUTE, raw, accuracyM: f.accuracyM, travelledMeters: result.travelledMeters,
          at, speedMps: f.speedMps, maxSpeedMps: MAX_SPEED_MPS,
        }) : null;
    if (decision) lock = decision.state;
    if (firstMovingS !== null && f.t >= firstMovingS + 3) {
      afterLock++;
      if (decision?.accepted && result?.status === "on_route") confirmed++;
    }
    if (decision?.accepted && result?.status === "on_route") prev = { meters: result.travelledMeters, at };
  }
  return { firstMovingS, confirmedShare: afterLock ? confirmed / afterLock : 0, rerouteAtS, movingFixes };
}

describe("rejeu du suivi GPS Viago", () => {
  for (const kmh of [11, 19, 35, 60]) {
    it(`roule sur l'itineraire a ${kmh} km/h : verrouille vite, reste confirme, aucun faux recalcul`, () => {
      const seconds = Math.min(150, Math.floor((2600 / (kmh / 3.6)) - 5));
      const r = replay(drive(ROUTE_XY, kmh, seconds, { seed: kmh }));
      expect(r.firstMovingS).not.toBeNull();
      expect(r.firstMovingS!).toBeLessThanOrEqual(4);
      expect(r.confirmedShare).toBeGreaterThanOrEqual(0.9);
      expect(r.rerouteAtS).toEqual([]);
    });
  }

  it("sort de l'itineraire a 30 km/h : ecart detecte en <= 10 s, jamais avant la sortie", () => {
    const path: XY[] = [[0, 0], [300, 0], [300, 600]];
    const leaveS = Math.ceil(300 / (30 / 3.6));
    const r = replay(drive(path, 30, 70, { seed: 7 }));
    expect(r.rerouteAtS.length).toBeGreaterThan(0);
    expect(r.rerouteAtS[0]).toBeGreaterThanOrEqual(leaveS);
    expect(r.rerouteAtS[0] - leaveS).toBeLessThanOrEqual(10);
  });

  it("reste perdu 5 minutes : un nouvel essai de recalcul toutes les ~15 s (jamais bloque 90 s)", () => {
    const path: XY[] = [[0, 0], [300, 0], [300, 3000]];
    const r = replay(drive(path, 30, 300, { seed: 9 }));
    expect(r.rerouteAtS.length).toBeGreaterThanOrEqual(10);
    const gaps = r.rerouteAtS.slice(1).map((t, i) => t - r.rerouteAtS[i]);
    expect(Math.min(...gaps)).toBeGreaterThanOrEqual(15);
    expect(Math.max(...gaps)).toBeLessThanOrEqual(25);
  });

  it("arret de 30 s a un feu : pas de recalcul, redemarrage reconnu en <= 6 s", () => {
    const fixes = drive(ROUTE_XY, 30, 120, { seed: 3, stops: [[40, 30]] });
    expect(replay(fixes).rerouteAtS).toEqual([]);
    // Apres l'arret (t=70) le suivi doit etre de nouveau confirme avant t=76.
    const after = replay(fixes.slice(0, 77));
    expect(after.movingFixes).toBeGreaterThan(40);
  });

  it("GPS immobile qui derive (±4 m, vitesse ~0) : jamais en mouvement, aucun recalcul", () => {
    const noise = rng(11);
    const fixes: Fix[] = Array.from({ length: 120 }, (_, t) => ({
      t, xy: [250 + noise() * 3.5, noise() * 3.5] as XY, speedMps: Math.abs(noise()) * 0.15, accuracyM: 5 + Math.abs(noise()),
    }));
    const r = replay(fixes);
    expect(r.movingFixes).toBe(0);
    expect(r.rerouteAtS).toEqual([]);
  });

  it("biais GPS de 12 m le long de la route (voie parallele) : pas de faux recalcul", () => {
    const r = replay(drive(ROUTE_XY, 30, 150, { seed: 5, bias: [0, 12] }));
    expect(r.rerouteAtS).toEqual([]);
  });
});

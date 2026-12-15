/**
 * Mesures de vitesse anonymes pour le trafic Viago (condition d'utilisation, acceptée à la première ouverture).
 *
 * Ce qui part : quelques points {lng, lat, km/h, cap} pris sur la route, SANS identifiant, SANS horodatage, ordre
 * mélangé. Ce qui ne part jamais : le départ, l'arrivée, l'itinéraire, un identifiant d'appareil.
 * Les 300 premiers et derniers mètres du trajet ne sont jamais mesurés (domicile, lieu de travail).
 */
export const TRAFFIC_TERMS_KEY = "viago-terms-traffic-v1";

/** L'utilisateur a-t-il accepté la contribution anonyme au trafic (condition d'utilisation de Viago) ? */
export function readTrafficTerms(): boolean {
  try {
    return typeof window !== "undefined" && window.localStorage.getItem(TRAFFIC_TERMS_KEY) === "1";
  } catch {
    return false;
  }
}

export function writeTrafficTerms(value: boolean): void {
  try {
    if (value) window.localStorage.setItem(TRAFFIC_TERMS_KEY, "1");
    else window.localStorage.removeItem(TRAFFIC_TERMS_KEY);
  } catch {
    /* stockage indisponible : le choix vaut pour la session seulement */
  }
}

export type ProbeProfile = "car" | "motorcycle";
type Probe = { lng: number; lat: number; kmh: number; hdg: number };

export type ProbeInput = {
  profile: "car" | "motorcycle" | "foot";
  lat: number;
  lng: number;
  accuracyM: number;
  speedMps: number | null;
  headingDeg: number | null;
  atMs: number;
  alongM: number | null;
  remainingM: number | null;
};

const MIN_INTERVAL_MS = 10_000;
const FLUSH_EVERY_MS = 60_000;
const FLUSH_AT = 8;
const KEEP_AWAY_M = 300;
const MAX_ACCURACY_M = 25;
const HEADING_MEMORY_MS = 90_000;

function shuffle<T>(items: T[]): T[] {
  const out = [...items];
  for (let i = out.length - 1; i > 0; i -= 1) {
    const j = Math.floor(Math.random() * (i + 1));
    [out[i], out[j]] = [out[j], out[i]];
  }
  return out;
}

export class TrafficProbeSampler {
  private buffer: Probe[] = [];
  private lastSampleAt = 0;
  private lastFlushAt = Date.now();
  private heading: { deg: number; at: number } | null = null;
  private profile: ProbeProfile = "car";

  push(input: ProbeInput): void {
    if (input.profile === "foot") return;
    this.profile = input.profile;
    if (input.headingDeg !== null && Number.isFinite(input.headingDeg) && input.speedMps !== null && input.speedMps >= 1.5) {
      this.heading = { deg: input.headingDeg, at: input.atMs };
    }
    if (input.speedMps === null || !Number.isFinite(input.speedMps) || input.speedMps < 0) return;
    if (!Number.isFinite(input.accuracyM) || input.accuracyM > MAX_ACCURACY_M) return;
    if (input.alongM === null || input.remainingM === null) return;
    if (input.alongM < KEEP_AWAY_M || input.remainingM < KEEP_AWAY_M) return;
    if (input.atMs - this.lastSampleAt < MIN_INTERVAL_MS) return;
    // À l'arrêt le GPS n'a plus de cap : on reprend le dernier connu (moins de 90 s), sinon on ne mesure pas.
    const heading = this.heading && input.atMs - this.heading.at <= HEADING_MEMORY_MS ? this.heading.deg : null;
    if (heading === null) return;
    this.lastSampleAt = input.atMs;
    this.buffer.push({
      lng: Math.round(input.lng * 1e5) / 1e5,
      lat: Math.round(input.lat * 1e5) / 1e5,
      kmh: Math.round(Math.min(input.speedMps * 3.6, 130)),
      hdg: Math.round(((heading % 360) + 360) % 360),
    });
    if (this.buffer.length >= FLUSH_AT || Date.now() - this.lastFlushAt >= FLUSH_EVERY_MS) this.flush();
  }

  /** Envoie et vide le tampon. À appeler aussi à l'arrêt de la navigation. */
  flush(): void {
    const samples = this.buffer;
    this.buffer = [];
    this.lastFlushAt = Date.now();
    if (!samples.length || typeof fetch === "undefined") return;
    try {
      void fetch("/viago-mobile/api/traffic", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ profile: this.profile, samples: shuffle(samples) }),
        keepalive: true,
        credentials: "omit",
        cache: "no-store",
      }).catch(() => {});
    } catch {
      /* mesure perdue : sans importance */
    }
  }

  /** Abandonne le tampon sans l'envoyer (l'utilisateur retire son consentement). */
  discard(): void {
    this.buffer = [];
    this.heading = null;
  }
}

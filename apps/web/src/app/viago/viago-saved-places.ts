// Lieux enregistres sur l'appareil (Maison, Travail, destinations recentes). Stockage local uniquement.
export type SavedPlace = { lat: number; lng: number; label: string };
export type SavedPlaces = { home: SavedPlace | null; work: SavedPlace | null; recents: SavedPlace[] };

const KEY = "viago-saved-places-v1";
const MAX_RECENTS = 5;

const EMPTY: SavedPlaces = { home: null, work: null, recents: [] };

function valid(p: unknown): p is SavedPlace {
  if (p === null || typeof p !== "object") return false;
  const o = p as Record<string, unknown>;
  return typeof o.lat === "number" && Number.isFinite(o.lat) && Math.abs(o.lat) <= 90 &&
    typeof o.lng === "number" && Number.isFinite(o.lng) && Math.abs(o.lng) <= 180 &&
    typeof o.label === "string" && o.label.length > 0 && o.label.length <= 120;
}

export function loadSavedPlaces(): SavedPlaces {
  try {
    const raw = window.localStorage.getItem(KEY);
    if (!raw) return EMPTY;
    const data = JSON.parse(raw) as Record<string, unknown>;
    return {
      home: valid(data.home) ? data.home : null,
      work: valid(data.work) ? data.work : null,
      recents: Array.isArray(data.recents) ? data.recents.filter(valid).slice(0, MAX_RECENTS) : [],
    };
  } catch {
    return EMPTY;
  }
}

export function storeSavedPlaces(next: SavedPlaces): void {
  try { window.localStorage.setItem(KEY, JSON.stringify(next)); } catch { /* stockage indisponible : sans effet */ }
}

/** Ajoute une destination en tete des recentes (sans doublon a ~30 m pres ou de meme nom). */
export function withRecent(current: SavedPlaces, place: SavedPlace): SavedPlaces {
  const near = (a: SavedPlace) => a.label === place.label ||
    (Math.abs(a.lat - place.lat) < 0.0003 && Math.abs(a.lng - place.lng) < 0.0003);
  return { ...current, recents: [place, ...current.recents.filter((r) => !near(r))].slice(0, MAX_RECENTS) };
}

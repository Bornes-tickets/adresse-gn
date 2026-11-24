// Horaires d'ouverture d'un lieu Adresse GN (fuseau Africa/Conakry, UTC+0).
// Formats acceptes par jour : "08:00-20:00", "8h-20h30", "24/7", "ferme". Plusieurs plages separees par ",".
export type OpeningHours = Record<string, string> | null | undefined;
export type OpenState = { state: "open" | "closing" | "closed" | "unknown"; label: string };
export type HoursRow = { key: string; label: string; text: string; today: boolean };

const WEEK = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"] as const;
const DAY_NAME: Record<string, string> = { mon: "Lundi", tue: "Mardi", wed: "Mercredi", thu: "Jeudi", fri: "Vendredi", sat: "Samedi", sun: "Dimanche" };
const DAY_SHORT: Record<string, string> = { mon: "lun.", tue: "mar.", wed: "mer.", thu: "jeu.", fri: "ven.", sat: "sam.", sun: "dim." };
type Range = { open: number; close: number };
type Parsed = "24h" | "closed" | Range[] | null;

const hhmm = (min: number) => { const m = ((min % 1440) + 1440) % 1440; return `${String(Math.floor(m / 60)).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`; };

export function parseDay(value: unknown): Parsed {
  if (typeof value !== "string") return null;
  const v = value.trim().toLowerCase();
  if (!v) return null;
  if (/^(24\s*\/\s*7|24\s*h(\s*\/\s*24)?|24h24|00:00\s*-\s*24:00|0h\s*-\s*24h)$/.test(v)) return "24h";
  if (/^(ferme|fermé|closed|-|—)$/.test(v)) return "closed";
  const ranges: Range[] = [];
  for (const part of v.split(/[,;]/)) {
    const m = part.trim().match(/^(\d{1,2})\s*[:h]\s*(\d{2})?\s*[-–à]\s*(\d{1,2})\s*[:h]\s*(\d{2})?$/);
    if (!m) return null;
    const open = Number(m[1]) * 60 + Number(m[2] ?? 0);
    const close = Number(m[3]) * 60 + Number(m[4] ?? 0);
    if (open > 1440 || close > 1440) return null;
    ranges.push({ open, close });
  }
  return ranges.length ? ranges : null;
}

export function conakryNow(now: Date): { day: string; minutes: number } {
  const parts = new Intl.DateTimeFormat("en-GB", { timeZone: "Africa/Conakry", weekday: "short", hour: "2-digit", minute: "2-digit", hour12: false }).formatToParts(now);
  const get = (t: string) => parts.find((p) => p.type === t)?.value ?? "";
  return { day: get("weekday").slice(0, 3).toLowerCase(), minutes: (Number(get("hour")) % 24) * 60 + Number(get("minute")) };
}

const hasDayKeys = (h: Record<string, string>) => WEEK.some((d) => d in h);

export function computeOpenState(hours: OpeningHours, now: Date = new Date()): OpenState {
  if (!hours || typeof hours !== "object" || !Object.keys(hours).length) return { state: "unknown", label: "Horaires non renseignés" };
  if (!hasDayKeys(hours)) {
    const all = Object.values(hours).map(parseDay);
    return all.length && all.every((p) => p === "24h") ? { state: "open", label: "Ouvert 24h/24" } : { state: "unknown", label: "Horaires non renseignés" };
  }
  const { day, minutes } = conakryNow(now);
  const idx = WEEK.indexOf(day as (typeof WEEK)[number]);
  if (idx < 0) return { state: "unknown", label: "Horaires non renseignés" };
  const today = parseDay(hours[day]);
  const yesterday = parseDay(hours[WEEK[(idx + 6) % 7]]);
  // Plage de la veille qui deborde apres minuit.
  if (Array.isArray(yesterday)) {
    const r = yesterday.find((x) => x.close <= x.open && minutes < x.close);
    if (r) return { state: r.close - minutes <= 60 ? "closing" : "open", label: `${r.close - minutes <= 60 ? "Ferme bientôt" : "Ouvert"} · jusqu'à ${hhmm(r.close)}` };
  }
  if (today === "24h") return { state: "open", label: "Ouvert 24h/24" };
  if (Array.isArray(today)) {
    for (const r of today) {
      const overnight = r.close <= r.open;
      const end = overnight ? 1440 : r.close;
      if (minutes >= r.open && minutes < end) {
        const left = (overnight ? r.close + 1440 : r.close) - minutes;
        return { state: left <= 60 ? "closing" : "open", label: `${left <= 60 ? "Ferme bientôt" : "Ouvert"} · jusqu'à ${hhmm(r.close)}` };
      }
    }
    const later = today.filter((r) => r.open > minutes).sort((a, b) => a.open - b.open)[0];
    if (later) return { state: "closed", label: `Fermé · ouvre à ${hhmm(later.open)}` };
  }
  for (let i = 1; i <= 7; i += 1) {
    const key = WEEK[(idx + i) % 7];
    const p = parseDay(hours[key]);
    if (p === "24h") return { state: "closed", label: `Fermé · ouvre ${i === 1 ? "demain" : DAY_SHORT[key]}` };
    if (Array.isArray(p)) return { state: "closed", label: `Fermé · ouvre ${i === 1 ? "demain" : DAY_SHORT[key]} à ${hhmm(p[0].open)}` };
  }
  return { state: "closed", label: "Fermé" };
}

export function hoursRows(hours: OpeningHours, now: Date = new Date()): HoursRow[] {
  if (!hours || typeof hours !== "object") return [];
  const fmt = (v: unknown): string => {
    const p = parseDay(v);
    if (p === "24h") return "24h/24";
    if (p === "closed" || p === null && v === undefined) return "Fermé";
    if (Array.isArray(p)) return p.map((r) => `${hhmm(r.open)} – ${hhmm(r.close)}`).join(", ");
    return typeof v === "string" && v.trim() ? v.trim() : "Fermé";
  };
  if (!hasDayKeys(hours)) {
    return Object.entries(hours).map(([k, v]) => ({ key: k, label: k === "reception" ? "Réception" : k.charAt(0).toUpperCase() + k.slice(1), text: fmt(v), today: false }));
  }
  const { day } = conakryNow(now);
  return WEEK.map((d) => ({ key: d, label: DAY_NAME[d], text: fmt(hours[d]), today: d === day }));
}

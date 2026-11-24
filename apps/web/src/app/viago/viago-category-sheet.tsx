"use client";
// Parcours par catégorie : tous les lieux d'une catégorie, triés par distance, filtre « ouvert maintenant ».
import { useEffect, useMemo, useState } from "react";
import { Phone, X } from "lucide-react";
import { computeOpenState, type OpeningHours } from "@/features/viago/opening-hours";

export type CategoryHit = {
  public_number: string; name: string; category: string; commune: string | null; phone: string | null;
  lat: number; lng: number; distance_m: number | null; opening_hours?: OpeningHours;
};
type Props = {
  word: string; title: string; position: { lat: number; lng: number } | null;
  onPick: (hit: CategoryHit) => void; onClose: () => void;
};

const CHIP: Record<string, string> = {
  open: "bg-emerald-100 text-emerald-800", closing: "bg-amber-100 text-amber-800",
  closed: "bg-red-100 text-red-700", unknown: "bg-slate-100 text-slate-600",
};
export function formatDistance(m: number): string {
  return m < 950 ? `${Math.round(m / 10) * 10} m` : `${(m / 1000).toFixed(m < 10000 ? 1 : 0).replace(".", ",")} km`;
}

export default function ViagoCategorySheet({ word, title, position, onPick, onClose }: Props) {
  const [hits, setHits] = useState<CategoryHit[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [openOnly, setOpenOnly] = useState(false);

  useEffect(() => {
    const ctl = new AbortController();
    setHits(null); setFailed(false);
    const params = new URLSearchParams({ q: word });
    if (position) { params.set("lat", String(position.lat)); params.set("lng", String(position.lng)); }
    fetch(`/viago-mobile/api/places?${params.toString()}`, { headers: { Accept: "application/json" }, cache: "no-store", signal: ctl.signal })
      .then((r) => r.json())
      .then((d: { status?: string; results?: CategoryHit[] }) => {
        if (d.status === "ok" && Array.isArray(d.results)) setHits(d.results.filter((h) => Number.isFinite(h.lat) && Number.isFinite(h.lng)));
        else setFailed(true);
      })
      .catch((e: unknown) => { if ((e as { name?: string })?.name !== "AbortError") setFailed(true); });
    return () => ctl.abort();
  }, [word, position?.lat, position?.lng]); // eslint-disable-line react-hooks/exhaustive-deps

  const rows = useMemo(() => {
    const now = new Date();
    const list = (hits ?? []).map((h) => ({ hit: h, open: computeOpenState(h.opening_hours, now) }));
    const filtered = openOnly ? list.filter((r) => r.open.state === "open" || r.open.state === "closing") : list;
    return filtered.sort((a, b) => (a.hit.distance_m ?? 1e12) - (b.hit.distance_m ?? 1e12) || a.hit.name.localeCompare(b.hit.name, "fr"));
  }, [hits, openOnly]);

  return (
    <div className="pointer-events-auto absolute inset-x-0 bottom-0 z-[572] mx-auto flex max-h-[78dvh] max-w-[520px] flex-col rounded-t-[28px] bg-white shadow-[0_-8px_30px_rgba(10,30,50,0.3)]" role="dialog" aria-label={title}>
      <div className="px-4 pb-2 pt-3">
        <div className="mx-auto mb-2 h-1.5 w-10 rounded-full bg-slate-300" aria-hidden="true" />
        <div className="flex items-center justify-between gap-2">
          <div>
            <p className="text-xl font-extrabold text-slate-900">{title}</p>
            <p className="text-[12px] text-slate-500">{hits === null ? (failed ? "Indisponible" : "Chargement…") : `${rows.length} lieu${rows.length > 1 ? "x" : ""}${position ? " · du plus proche au plus loin" : ""}`}</p>
          </div>
          <button type="button" onClick={onClose} aria-label="Fermer la liste" className="flex size-9 shrink-0 items-center justify-center rounded-full bg-slate-100 text-slate-700"><X className="size-5" /></button>
        </div>
        <div className="mt-2 flex gap-2">
          <button type="button" aria-pressed={openOnly} onClick={() => setOpenOnly((v) => !v)}
            className={`rounded-full border px-3 py-1.5 text-[13px] font-semibold ${openOnly ? "border-emerald-600 bg-emerald-600 text-white" : "border-slate-300 bg-white text-slate-800"}`}>Ouvert maintenant</button>
        </div>
      </div>
      <ul className="overflow-y-auto px-4 pb-[calc(1.5rem+env(safe-area-inset-bottom,0px))]">
        {rows.map(({ hit, open }) => (
          <li key={hit.public_number} className="border-t border-slate-100">
            <div className="flex items-center gap-2 py-3">
              <button type="button" onClick={() => onPick(hit)} className="min-w-0 flex-1 text-left active:opacity-70">
                <span className="block truncate text-[15px] font-bold text-slate-900">{hit.name}</span>
                <span className="mt-0.5 block truncate text-[12px] text-slate-500">{[hit.commune, hit.distance_m !== null ? formatDistance(hit.distance_m) : null].filter(Boolean).join(" · ")}</span>
                <span className={`mt-1 inline-block rounded-full px-2 py-0.5 text-[11px] font-bold ${CHIP[open.state]}`}>{open.label}</span>
              </button>
              {hit.phone && <a href={`tel:${hit.phone}`} aria-label={`Appeler ${hit.name}`} className="flex size-10 shrink-0 items-center justify-center rounded-full border border-slate-200 text-slate-700 active:bg-slate-100"><Phone className="size-4" /></a>}
            </div>
          </li>
        ))}
        {hits !== null && rows.length === 0 && (
          <li className="py-6 text-center text-sm text-slate-500">{openOnly ? "Aucun lieu ouvert en ce moment dans cette catégorie." : "Aucun lieu dans cette catégorie pour l’instant."}</li>
        )}
        {failed && <li className="py-6 text-center text-sm text-slate-500">Impossible de charger la liste. Réessayez.</li>}
      </ul>
    </div>
  );
}

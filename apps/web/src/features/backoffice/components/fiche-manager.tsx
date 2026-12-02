"use client";
// Vue d'un lieu hors édition : tarifs et photos en lecture seule, modération des avis (actions immédiates).
import { useState } from "react";
import { Eye, EyeOff } from "lucide-react";

import { getAccessToken } from "@/lib/supabase/browser";
import { formatPrice } from "@/features/fiche/fiche-api";
import { Stars } from "@/features/fiche/fiche-sections";

import { moderateReview, type AdminFiche } from "../establishment-api";

export function FicheViewer({ data, onChanged }: { data: AdminFiche; onChanged: () => void | Promise<void> }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const offers = data.offers ?? [];
  const photos = data.photos ?? [];
  const reviews = data.reviews ?? [];

  async function moderate(id: string, status: "published" | "hidden", reason?: string) {
    setBusy(true); setError("");
    try {
      const token = await getAccessToken();
      if (!token) throw new Error("Session expirée.");
      await moderateReview(token, id, status, reason);
      await onChanged();
    } catch (e) { setError(e instanceof Error ? e.message : "Action impossible."); }
    finally { setBusy(false); }
  }

  if (offers.length === 0 && photos.length === 0 && reviews.length === 0) return null;
  return (
    <div className="mt-5 space-y-5 border-t border-slate-100 pt-5">
      {error && <p role="alert" className="rounded-xl bg-red-50 p-3 text-sm text-red-700">{error}</p>}
      {offers.length > 0 && (
        <section>
          <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-400">Tarifs</h4>
          <ul className="mt-1 divide-y divide-slate-100">
            {offers.map((o) => (
              <li key={o.id} className={`flex items-baseline justify-between gap-3 py-1.5 text-sm ${o.is_active ? "" : "text-slate-400"}`}>
                <span className="min-w-0 truncate">{o.label}{!o.is_active && " (masqué)"}</span>
                <span className="shrink-0 font-semibold">{formatPrice(o.price_amount, o.currency, o.price_unit)}</span>
              </li>
            ))}
          </ul>
        </section>
      )}
      {photos.length > 0 && (
        <section>
          <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-400">Photos ({photos.length})</h4>
          <ul className="mt-2 flex gap-2 overflow-x-auto pb-1">
            {photos.map((p) => (
              <li key={p.id} className="h-16 w-24 shrink-0 overflow-hidden rounded-lg bg-slate-100">
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img src={p.url} alt={p.caption ?? "Photo"} loading="lazy" className="size-full object-cover" />
              </li>
            ))}
          </ul>
        </section>
      )}
      {reviews.length > 0 && (
        <section>
          <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-400">
            Avis · {data.rating?.count ?? 0} publié{(data.rating?.count ?? 0) > 1 ? "s" : ""}{data.rating?.average ? ` · moyenne ${data.rating.average}` : ""}
          </h4>
          <ul className="mt-1 divide-y divide-slate-100">
            {reviews.map((r) => (
              <li key={r.id} className={`flex items-start gap-3 py-2.5 text-sm ${r.status === "hidden" ? "opacity-60" : ""}`}>
                <div className="min-w-0 flex-1">
                  <p className="font-semibold">{r.author} <Stars value={r.rating} className="inline size-3.5" /></p>
                  {r.comment && <p className="text-slate-600">{r.comment}</p>}
                  {r.status === "hidden" && <p className="text-xs font-semibold text-amber-700">Masqué{r.hidden_reason ? ` : ${r.hidden_reason}` : ""}</p>}
                </div>
                <button type="button" disabled={busy} className="inline-flex items-center gap-1 rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-semibold hover:bg-slate-50 disabled:opacity-50" onClick={() => {
                  if (r.status === "published") {
                    const reason = window.prompt("Motif du masquage (facultatif)");
                    if (reason !== null) void moderate(r.id, "hidden", reason.trim());
                  } else void moderate(r.id, "published");
                }}>{r.status === "published" ? <><EyeOff className="size-3.5" />Masquer</> : <><Eye className="size-3.5" />Republier</>}</button>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}

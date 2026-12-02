"use client";
// Avis reçus par le lieu, avec réponse du propriétaire (forfaits qui incluent « répondre aux avis »).
import { useCallback, useEffect, useState } from "react";

import { fetchAdminFiche, ownerScope, replyToReview, type AdminFiche } from "@/features/backoffice/establishment-api";
import { getAccessToken } from "@/lib/supabase/browser";

export function OwnerReviewsReply({ addressId }: { addressId: string }) {
  const [data, setData] = useState<AdminFiche | null>(null);
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const token = await getAccessToken();
      if (!token) return;
      setData(await fetchAdminFiche(token, ownerScope(addressId)));
    } catch { /* la fiche n'existe pas encore : rien à afficher */ }
  }, [addressId]);
  useEffect(() => { void load(); }, [load]);

  const send = async (reviewId: string, reply: string | null) => {
    setBusy(reviewId); setError(null);
    try {
      const token = await getAccessToken();
      if (!token) throw new Error("Session expirée, reconnectez-vous.");
      await replyToReview(token, addressId, reviewId, reply);
      setDrafts((d) => ({ ...d, [reviewId]: "" }));
      await load();
    } catch (e) { setError(e instanceof Error ? e.message : "Action impossible."); }
    finally { setBusy(null); }
  };

  const reviews = data?.reviews ?? [];
  if (!data || reviews.length === 0) return null;
  const canReply = Boolean(data.can_reply_reviews);

  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-4">
      <div className="flex flex-wrap items-center gap-2">
        <h2 className="text-base font-semibold text-slate-950">Avis reçus ({reviews.length})</h2>
        {data.verified && <span className="rounded-full bg-emerald-50 px-2.5 py-0.5 text-xs font-bold text-emerald-700">✓ Établissement vérifié</span>}
      </div>
      {!canReply && <p className="mt-1 text-xs text-slate-500">Répondre aux avis est inclus dans le forfait Pro Plus.</p>}
      {error && <p className="mt-2 text-sm text-red-600">{error}</p>}
      <ul className="mt-3 divide-y divide-slate-100">
        {reviews.map((r) => (
          <li key={r.id} className="py-3">
            <p className="text-sm font-semibold text-slate-900">{r.author} · {"★".repeat(r.rating)}<span className="text-slate-300">{"★".repeat(5 - r.rating)}</span></p>
            {r.comment && <p className="mt-1 text-sm text-slate-700">{r.comment}</p>}
            {r.owner_reply && (
              <div className="mt-2 rounded-xl bg-slate-50 px-3 py-2 text-sm text-slate-700">
                <p className="text-[11px] font-bold text-slate-600">Votre réponse</p>
                <p>{r.owner_reply}</p>
                {canReply && <button type="button" disabled={busy === r.id} onClick={() => void send(r.id, null)} className="mt-1 text-[11px] font-semibold text-red-600">Supprimer la réponse</button>}
              </div>
            )}
            {canReply && !r.owner_reply && (
              <div className="mt-2 space-y-2">
                <textarea value={drafts[r.id] ?? ""} onChange={(e) => setDrafts((d) => ({ ...d, [r.id]: e.target.value }))} maxLength={1000} rows={2} placeholder="Votre réponse publique" className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm" />
                <button type="button" disabled={busy === r.id || !(drafts[r.id] ?? "").trim()} onClick={() => void send(r.id, (drafts[r.id] ?? "").trim())} className="rounded-lg bg-slate-900 px-3 py-1.5 text-sm font-semibold text-white disabled:opacity-40">Répondre</button>
              </div>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}

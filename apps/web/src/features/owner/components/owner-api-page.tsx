"use client";
// Accès API (forfait Multi-sites) : clés personnelles en lecture seule pour vos propres outils.
import { useCallback, useEffect, useState } from "react";

import { getAccessToken } from "@/lib/supabase/browser";

const API_BASE_URL = (process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000").replace(/\/$/, "");

type Keys = {
  can_use: boolean; max_keys: number;
  keys: { id: string; name: string; prefix: string; created_at: string; last_used_at: string | null; calls_this_month: number }[];
};

async function call(path: string, init: RequestInit = {}) {
  const token = await getAccessToken();
  if (!token) throw new Error("Session expirée, reconnectez-vous.");
  const r = await fetch(`${API_BASE_URL}/api/v1/owner/api-keys/${path}`, {
    ...init, cache: "no-store",
    headers: { Authorization: `Bearer ${token}`, ...(init.body ? { "Content-Type": "application/json" } : {}) },
  });
  if (!r.ok) { const b = await r.json().catch(() => ({})) as { detail?: string }; throw new Error(b.detail ?? "Action impossible."); }
  return r.status === 204 ? null : r.json();
}

export function OwnerApiPage() {
  const [data, setData] = useState<Keys | null>(null);
  const [name, setName] = useState("");
  const [fresh, setFresh] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try { setData(await call("") as Keys); } catch (e) { setError(e instanceof Error ? e.message : "Indisponible."); }
  }, []);
  useEffect(() => { void load(); }, [load]);

  const act = async (fn: () => Promise<void>) => {
    setBusy(true); setError(null);
    try { await fn(); await load(); } catch (e) { setError(e instanceof Error ? e.message : "Action impossible."); }
    finally { setBusy(false); }
  };

  return (
    <div className="mx-auto max-w-3xl space-y-5">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-slate-950">Accès API</h1>
        <p className="mt-1 text-sm text-slate-500">Lisez vos adresses, vos statistiques et vos avis depuis vos propres outils. Accès en lecture seule, limité à 10 000 appels par mois et par clé.</p>
      </div>
      {error && <p className="text-sm text-red-600">{error}</p>}

      {fresh && (
        <div className="rounded-2xl border border-emerald-200 bg-emerald-50 p-4">
          <p className="text-sm font-semibold text-emerald-800">Votre nouvelle clé — copiez-la maintenant, elle ne sera plus affichée.</p>
          <code className="mt-2 block break-all rounded-lg bg-white px-3 py-2 text-xs text-slate-900">{fresh}</code>
          <div className="mt-2 flex gap-3">
            <button type="button" onClick={() => void navigator.clipboard?.writeText(fresh)} className="text-xs font-semibold text-emerald-800">Copier</button>
            <button type="button" onClick={() => setFresh(null)} className="text-xs font-semibold text-slate-600">J&apos;ai copié la clé</button>
          </div>
        </div>
      )}

      {data && (
        <section className="rounded-2xl border border-slate-200 bg-white p-4">
          <h2 className="text-base font-semibold text-slate-950">Mes clés ({data.keys.length}/{data.max_keys})</h2>
          {!data.can_use && <p className="mt-1 text-xs text-slate-500">L&apos;accès API est inclus dans le forfait Multi-sites.</p>}
          <ul className="mt-2 divide-y divide-slate-100">
            {data.keys.map((k) => (
              <li key={k.id} className="flex items-center justify-between gap-2 py-2 text-sm">
                <span>
                  <span className="font-medium text-slate-900">{k.name}</span>{" "}
                  <span className="text-slate-500">{k.prefix}… · {k.calls_this_month} appels ce mois{k.last_used_at ? ` · dernier : ${new Date(k.last_used_at).toLocaleDateString("fr-FR")}` : ""}</span>
                </span>
                <button type="button" disabled={busy} onClick={() => { if (window.confirm("Révoquer cette clé ? Les outils qui l'utilisent cesseront de fonctionner.")) void act(async () => { await call(`${k.id}/`, { method: "DELETE" }); }); }} className="text-xs font-semibold text-red-600">Révoquer</button>
              </li>
            ))}
            {data.keys.length === 0 && <li className="py-2 text-sm text-slate-500">Aucune clé pour l&apos;instant.</li>}
          </ul>
          {data.can_use && (
            <form className="mt-3 flex flex-wrap gap-2" onSubmit={(e) => { e.preventDefault(); void act(async () => { const r = await call("", { method: "POST", body: JSON.stringify({ name }) }) as { key: string }; setFresh(r.key); setName(""); }); }}>
              <input value={name} onChange={(e) => setName(e.target.value)} maxLength={60} placeholder="Nom de la clé (ex. mon site)" className="min-w-0 flex-1 rounded-xl border border-slate-300 px-3 py-2 text-sm" />
              <button type="submit" disabled={busy} className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-semibold text-white disabled:opacity-40">Créer une clé</button>
            </form>
          )}
        </section>
      )}

      <section className="rounded-2xl border border-slate-200 bg-white p-4 text-sm text-slate-700">
        <h2 className="text-base font-semibold text-slate-950">Utilisation</h2>
        <p className="mt-1">Envoyez votre clé dans l&apos;en-tête <code>Authorization: Api-Key VOTRE_CLE</code>.</p>
        <ul className="mt-2 list-disc space-y-1 pl-5 text-xs">
          <li><code>GET /api/v1/partner/addresses/</code> : vos adresses, notes et badge.</li>
          <li><code>GET /api/v1/partner/statistics/?days=30</code> (ou 90) : recherches et itinéraires.</li>
          <li><code>GET /api/v1/partner/addresses/&lt;numéro&gt;/reviews/</code> : avis et réponses d&apos;un lieu.</li>
        </ul>
        <pre className="mt-3 overflow-x-auto rounded-lg bg-slate-950 p-3 text-[11px] text-slate-100">{`curl -H "Authorization: Api-Key VOTRE_CLE" \\\n  ${API_BASE_URL}/api/v1/partner/addresses/`}</pre>
      </section>
    </div>
  );
}

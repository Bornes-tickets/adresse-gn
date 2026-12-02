"use client";
// Statistiques de consultation : recherches et itinéraires, par adresse et par jour (30 ou 90 jours selon le forfait).
import { useCallback, useEffect, useState } from "react";

import { getAccessToken } from "@/lib/supabase/browser";

const API_BASE_URL = (process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000").replace(/\/$/, "");

type Stats = {
  window_days: number; max_days: number; can_export: boolean; multi_site: boolean;
  totals: { searches: number; routes: number };
  addresses: { address_id: string; beacon_number: string; name: string; searches: number; routes: number }[];
  daily: { date: string; searches: number; routes: number }[];
};

async function call(path: string, token: string) {
  const r = await fetch(`${API_BASE_URL}/api/v1/owner/statistics/${path}`, { headers: { Authorization: `Bearer ${token}` }, cache: "no-store" });
  if (!r.ok) { const b = await r.json().catch(() => ({})) as { detail?: string }; throw new Error(b.detail ?? "Statistiques indisponibles."); }
  return r;
}

export function OwnerStatsPage() {
  const [days, setDays] = useState(30);
  const [stats, setStats] = useState<Stats | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setError(null);
    try {
      const token = await getAccessToken();
      if (!token) throw new Error("Session expirée, reconnectez-vous.");
      setStats(await (await call(`?days=${days}`, token)).json() as Stats);
    } catch (e) { setError(e instanceof Error ? e.message : "Statistiques indisponibles."); }
  }, [days]);
  useEffect(() => { void load(); }, [load]);

  const exportCsv = async () => {
    try {
      const token = await getAccessToken();
      if (!token) throw new Error("Session expirée, reconnectez-vous.");
      const blob = await (await call(`?days=${days}&export=csv`, token)).blob();
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob); a.download = `statistiques-${days}j.csv`; a.click();
      URL.revokeObjectURL(a.href);
    } catch (e) { setError(e instanceof Error ? e.message : "Export impossible."); }
  };

  const peak = Math.max(1, ...(stats?.daily ?? []).map((d) => d.searches + d.routes));

  return (
    <div className="mx-auto max-w-4xl space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-950">Statistiques</h1>
          <p className="mt-1 text-sm text-slate-500">{stats?.multi_site ? "Vue consolidée de tous vos lieux." : "Consultations de vos adresses."}</p>
        </div>
        <div className="flex items-center gap-2">
          {[30, 90].map((d) => (
            <button key={d} type="button" disabled={Boolean(stats && d > stats.max_days)} onClick={() => setDays(d)}
              className={`rounded-lg px-3 py-1.5 text-sm font-semibold ${days === d ? "bg-slate-900 text-white" : "border border-slate-300 text-slate-700 disabled:opacity-40"}`}>{d} jours</button>
          ))}
          {stats?.can_export && <button type="button" onClick={() => void exportCsv()} className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm font-semibold text-slate-700">Exporter (CSV)</button>}
        </div>
      </div>
      {error && <p className="text-sm text-red-600">{error}</p>}
      {stats && stats.max_days < 90 && <p className="text-xs text-slate-500">Historique de 90 jours et export inclus dans le forfait Pro Plus.</p>}
      {stats && (
        <>
          <div className="grid grid-cols-2 gap-3">
            <div className="rounded-2xl border border-slate-200 bg-white p-4"><p className="text-xs text-slate-500">Recherches</p><p className="text-2xl font-bold text-slate-900">{stats.totals.searches}</p></div>
            <div className="rounded-2xl border border-slate-200 bg-white p-4"><p className="text-xs text-slate-500">Itinéraires lancés</p><p className="text-2xl font-bold text-slate-900">{stats.totals.routes}</p></div>
          </div>
          <div className="rounded-2xl border border-slate-200 bg-white p-4">
            <p className="mb-2 text-sm font-semibold text-slate-900">Par jour</p>
            <div className="flex h-28 items-end gap-px" role="img" aria-label="Consultations par jour">
              {stats.daily.map((d) => (
                <div key={d.date} title={`${d.date} : ${d.searches} recherches, ${d.routes} itinéraires`} className="flex-1 rounded-sm bg-[#0b5d8f]/80" style={{ height: `${Math.max(2, ((d.searches + d.routes) / peak) * 100)}%` }} />
              ))}
            </div>
          </div>
          <div className="overflow-x-auto rounded-2xl border border-slate-200 bg-white">
            <table className="w-full text-left text-sm">
              <thead className="text-xs text-slate-500"><tr><th className="p-3">Adresse</th><th className="p-3">Numéro</th><th className="p-3 text-right">Recherches</th><th className="p-3 text-right">Itinéraires</th></tr></thead>
              <tbody>
                {stats.addresses.map((a) => (
                  <tr key={a.address_id} className="border-t border-slate-100"><td className="p-3 font-medium text-slate-900">{a.name}</td><td className="p-3 text-slate-600">{a.beacon_number}</td><td className="p-3 text-right">{a.searches}</td><td className="p-3 text-right">{a.routes}</td></tr>
                ))}
                {stats.addresses.length === 0 && <tr><td colSpan={4} className="p-4 text-center text-slate-500">Aucune adresse active pour le moment.</td></tr>}
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  );
}

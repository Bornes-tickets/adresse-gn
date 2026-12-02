"use client";
// Équipe : collaborateurs qui gèrent la fiche de vos lieux, et lieux qu'on vous a confiés.
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import { getAccessToken } from "@/lib/supabase/browser";

const API_BASE_URL = (process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000").replace(/\/$/, "");

type Team = {
  can_manage: boolean; max_members: number;
  members: { member_id: string; name: string; email: string | null; since: string }[];
  shared_with_me: { address_id: string; name: string; beacon_number: string; owner_name: string }[];
};

async function call(path: string, init: RequestInit = {}) {
  const token = await getAccessToken();
  if (!token) throw new Error("Session expirée, reconnectez-vous.");
  const r = await fetch(`${API_BASE_URL}/api/v1/owner/team/${path}`, {
    ...init, cache: "no-store",
    headers: { Authorization: `Bearer ${token}`, ...(init.body ? { "Content-Type": "application/json" } : {}) },
  });
  if (!r.ok) { const b = await r.json().catch(() => ({})) as { detail?: string }; throw new Error(b.detail ?? "Action impossible."); }
  return r.status === 204 ? null : r.json();
}

export function OwnerTeamPage() {
  const [team, setTeam] = useState<Team | null>(null);
  const [email, setEmail] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try { setTeam(await call("") as Team); } catch (e) { setError(e instanceof Error ? e.message : "Équipe indisponible."); }
  }, []);
  useEffect(() => { void load(); }, [load]);

  const act = async (fn: () => Promise<unknown>) => {
    setBusy(true); setError(null);
    try { await fn(); await load(); } catch (e) { setError(e instanceof Error ? e.message : "Action impossible."); }
    finally { setBusy(false); }
  };

  return (
    <div className="mx-auto max-w-3xl space-y-5">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-slate-950">Équipe</h1>
        <p className="mt-1 text-sm text-slate-500">Vos collaborateurs peuvent gérer la fiche de vos lieux : informations, tarifs, photos et réponses aux avis. Ils n&apos;ont pas accès à vos commandes ni à vos balises.</p>
      </div>
      {error && <p className="text-sm text-red-600">{error}</p>}

      {team && (
        <section className="rounded-2xl border border-slate-200 bg-white p-4">
          <h2 className="text-base font-semibold text-slate-950">Mon équipe ({team.members.length}/{team.max_members})</h2>
          {!team.can_manage && <p className="mt-1 text-xs text-slate-500">Les comptes d&apos;équipe sont inclus dans le forfait Pro Plus.</p>}
          <ul className="mt-2 divide-y divide-slate-100">
            {team.members.map((m) => (
              <li key={m.member_id} className="flex items-center justify-between gap-2 py-2 text-sm">
                <span><span className="font-medium text-slate-900">{m.name}</span> <span className="text-slate-500">{m.email}</span></span>
                <button type="button" disabled={busy} onClick={() => void act(() => call(`${m.member_id}/`, { method: "DELETE" }))} className="text-xs font-semibold text-red-600">Retirer</button>
              </li>
            ))}
            {team.members.length === 0 && <li className="py-2 text-sm text-slate-500">Personne pour l&apos;instant.</li>}
          </ul>
          {team.can_manage && (
            <form className="mt-3 flex flex-wrap gap-2" onSubmit={(e) => { e.preventDefault(); void act(async () => { await call("", { method: "POST", body: JSON.stringify({ email }) }); setEmail(""); }); }}>
              <input type="email" required value={email} onChange={(e) => setEmail(e.target.value)} placeholder="Email du compte à ajouter" className="min-w-0 flex-1 rounded-xl border border-slate-300 px-3 py-2 text-sm" />
              <button type="submit" disabled={busy || !email.trim()} className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-semibold text-white disabled:opacity-40">Ajouter</button>
              <p className="w-full text-xs text-slate-500">La personne doit déjà avoir un compte Adresse GN.</p>
            </form>
          )}
        </section>
      )}

      {team && team.shared_with_me.length > 0 && (
        <section className="rounded-2xl border border-slate-200 bg-white p-4">
          <h2 className="text-base font-semibold text-slate-950">Lieux qu&apos;on m&apos;a confiés</h2>
          <ul className="mt-2 divide-y divide-slate-100">
            {team.shared_with_me.map((a) => (
              <li key={a.address_id} className="flex items-center justify-between gap-2 py-2 text-sm">
                <span><span className="font-medium text-slate-900">{a.name}</span> <span className="text-slate-500">{a.beacon_number} · {a.owner_name}</span></span>
                <Link href={`/mon-compte/adresses/${a.address_id}/fiche`} className="text-xs font-semibold text-[#0b5d8f]">Gérer la fiche</Link>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}

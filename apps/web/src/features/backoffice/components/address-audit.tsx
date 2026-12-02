"use client";
// Historique d'audit lisible : une phrase par événement, les champs modifiés en « avant → après »,
// le détail technique (JSON) replié par défaut.
import { useMemo, useState } from "react";
import { ChevronDown, History } from "lucide-react";

type AuditEvent = {
  id: string;
  action: string;
  created_at: string | null;
  actor_id?: string | null;
  before: unknown;
  after: unknown;
};

const ACTIONS: Record<string, string> = {
  update: "Adresse modifiée",
  insert: "Adresse créée",
  "establishment.admin_save": "Fiche du lieu modifiée",
  "establishment.owner_save": "Fiche du lieu modifiée par le propriétaire",
  "establishment.offer_create": "Tarif ajouté",
  "establishment.offer_update": "Tarif modifié",
  "establishment.offer_delete": "Tarif supprimé",
  "establishment.photo_add": "Photo ajoutée",
  "establishment.photo_update": "Photo modifiée",
  "establishment.photo_delete": "Photo supprimée",
  "review.hidden": "Avis masqué",
  "review.published": "Avis republié",
};

const FIELDS: Record<string, string> = {
  name: "Nom", status: "Statut", category: "Catégorie", visibility: "Visibilité", verification_level: "Vérification",
  owner_id: "Propriétaire", beacon_id: "Balise", access_point_note: "Indication d’accès", accuracy_m: "Précision (m)",
  location: "Position", business_name: "Nom du lieu", phone: "Téléphone", description: "Description", cover_url: "Image de couverture",
  opening_hours: "Horaires", whatsapp: "WhatsApp", email: "E-mail", website: "Site web", languages: "Langues",
  payment_methods: "Paiement", amenities: "Équipements", price_range: "Gamme de prix", label: "Libellé", price_amount: "Prix",
  price_unit: "Unité", check_in: "Arrivée", check_out: "Départ", capacity: "Capacité", is_active: "Actif", caption: "Légende", rating: "Note", comment: "Commentaire",
};
const IGNORED = new Set(["updated_at", "created_at", "id", "commune_id", "district_id", "sector_id", "rating_avg", "rating_count"]);

function parse(value: unknown): Record<string, unknown> | null {
  let v = value;
  if (typeof v === "string") { try { v = JSON.parse(v); } catch { return null; } }
  return v && typeof v === "object" && !Array.isArray(v) ? (v as Record<string, unknown>) : null;
}

function show(key: string, value: unknown): string {
  if (value === null || value === undefined || value === "") return "—";
  if (key === "location") return "modifiée";
  if (typeof value === "boolean") return value ? "oui" : "non";
  if (typeof value === "string" && /^[0-9a-f]{8}-[0-9a-f]{4}-/.test(value)) return `${value.slice(0, 8)}…`;
  if (Array.isArray(value)) return value.length ? value.join(", ") : "—";
  if (typeof value === "object") return Object.entries(value as Record<string, unknown>).map(([k, v]) => `${k} ${String(v)}`).join(" · ");
  const text = String(value);
  return text.length > 70 ? `${text.slice(0, 70)}…` : text;
}

function changes(before: unknown, after: unknown): { label: string; from: string; to: string }[] {
  const b = parse(before) ?? {};
  const a = parse(after) ?? {};
  const out: { label: string; from: string; to: string }[] = [];
  for (const key of new Set([...Object.keys(b), ...Object.keys(a)])) {
    if (IGNORED.has(key)) continue;
    if (JSON.stringify(b[key] ?? null) === JSON.stringify(a[key] ?? null)) continue;
    out.push({ label: FIELDS[key] ?? key, from: show(key, b[key]), to: show(key, a[key]) });
  }
  return out;
}

function when(iso: string | null): string {
  if (!iso) return "—";
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? iso : d.toLocaleString("fr-FR", { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" });
}

function Event({ event }: { event: AuditEvent }) {
  const diff = useMemo(() => changes(event.before, event.after), [event.before, event.after]);
  const title = ACTIONS[event.action] ?? event.action;
  return (
    <li className="py-3">
      <div className="flex flex-wrap items-baseline justify-between gap-x-3">
        <p className="text-sm font-semibold text-slate-900">{title}</p>
        <p className="text-xs text-slate-400">{when(event.created_at)}</p>
      </div>
      {diff.length > 0 ? (
        <ul className="mt-1.5 space-y-0.5 text-[13px] text-slate-600">
          {diff.slice(0, 8).map((c) => (
            <li key={c.label}><span className="font-medium text-slate-700">{c.label}</span> : <span className="text-slate-400 line-through decoration-slate-300">{c.from}</span> → <span className="font-medium text-slate-900">{c.to}</span></li>
          ))}
          {diff.length > 8 && <li className="text-xs text-slate-400">+ {diff.length - 8} autre(s) champ(s)</li>}
        </ul>
      ) : null}
      <details className="mt-1.5 group">
        <summary className="cursor-pointer list-none text-xs font-medium text-slate-400 hover:text-slate-600 [&::-webkit-details-marker]:hidden">
          <span className="inline-flex items-center gap-1">Détails techniques<ChevronDown className="size-3 transition-transform group-open:rotate-180" /></span>
        </summary>
        <pre className="mt-2 max-h-48 overflow-auto whitespace-pre-wrap rounded-lg bg-slate-50 p-3 text-[11px] leading-relaxed text-slate-600">{JSON.stringify({ avant: parse(event.before) ?? event.before, après: parse(event.after) ?? event.after }, null, 2)}</pre>
      </details>
    </li>
  );
}

export function AddressAudit({ events }: { events: AuditEvent[] }) {
  const [all, setAll] = useState(false);
  const shown = all ? events : events.slice(0, 5);
  return (
    <section className="rounded-2xl border p-5">
      <div className="flex items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <History className="h-5 w-5 text-slate-400" />
          <h3 className="font-semibold">Historique</h3>
        </div>
        <span className="text-xs text-slate-400">{events.length} événement{events.length > 1 ? "s" : ""}</span>
      </div>
      {events.length === 0 ? (
        <p className="mt-3 text-sm text-slate-500">Aucun événement.</p>
      ) : (
        <>
          <ul className="mt-2 divide-y divide-slate-100">{shown.map((e) => <Event key={e.id} event={e} />)}</ul>
          {events.length > 5 && (
            <button type="button" onClick={() => setAll((v) => !v)} className="mt-2 text-xs font-semibold text-sky-700 hover:underline">
              {all ? "Réduire" : `Afficher les ${events.length - 5} autres`}
            </button>
          )}
        </>
      )}
    </section>
  );
}

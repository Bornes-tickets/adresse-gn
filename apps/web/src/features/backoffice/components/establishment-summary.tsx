"use client";
// Résumé lisible du lieu dans la fiche adresse : nom, téléphone, description, horaires par jour.
import { Clock } from "lucide-react";

import { computeOpenState, hoursRows, type OpeningHours } from "@/features/viago/opening-hours";

const TONE: Record<string, string> = {
  open: "bg-emerald-100 text-emerald-800", closing: "bg-amber-100 text-amber-800",
  closed: "bg-red-100 text-red-700", unknown: "bg-slate-100 text-slate-600",
};

export function EstablishmentSummary({ name, phone, description, hours }: {
  name: string; phone: string | null; description: string | null; hours: unknown;
}) {
  // l'API détail renvoie parfois les horaires sous forme de texte JSON
  let parsed: unknown = hours;
  if (typeof parsed === "string") { try { parsed = JSON.parse(parsed); } catch { parsed = null; } }
  const oh = (parsed && typeof parsed === "object" ? parsed : null) as OpeningHours;
  const state = computeOpenState(oh);
  const rows = hoursRows(oh);
  return (
    <div className="mt-3 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="min-w-0">
          <p className="text-base font-bold text-slate-900">{name}</p>
          {phone && <p className="text-sm text-slate-500">{phone}</p>}
        </div>
        <span className={`rounded-full px-2.5 py-1 text-xs font-bold ${TONE[state.state]}`}>{state.label}</span>
      </div>
      {description && <p className="text-sm leading-relaxed text-slate-600">{description}</p>}
      {rows.length > 0 && (
        <div>
          <p className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-slate-400"><Clock className="size-3.5" />Horaires</p>
          <ul className="mt-1 grid gap-x-6 sm:grid-cols-2">
            {rows.map((r) => (
              <li key={r.key} className={`flex justify-between border-b border-slate-100 py-1 text-sm ${r.today ? "font-bold text-slate-900" : "text-slate-600"}`}>
                <span>{r.label}</span><span>{r.text}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

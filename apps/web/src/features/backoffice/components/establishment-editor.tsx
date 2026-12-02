"use client";
// Formulaire de la fiche d'un lieu : nom, téléphone, horaires par jour, description, image.
// Les droits viennent du forfait de l'adresse (Pro Basic : profil ; Pro Plus : + description et image).
import { useCallback, useEffect, useState } from "react";
import { Pencil, Plus, Trash2 } from "lucide-react";

import { getAccessToken } from "@/lib/supabase/browser";
import { AMENITY_LABELS, LANGUAGE_LABELS, PAYMENT_LABELS } from "@/features/fiche/fiche-labels";

import { FicheViewer } from "./fiche-manager";
import { MediaDraftEditor, emptyDraft, syncMedia, toDraft, validateDraft, type MediaDraft } from "./fiche-media-draft";

import {
  EstablishmentApiError,
  fetchAdminFiche,
  saveEstablishment,
  type EstablishmentPayload,
  type AdminFiche,
} from "../establishment-api";

const DAYS = [
  ["mon", "Lundi"], ["tue", "Mardi"], ["wed", "Mercredi"], ["thu", "Jeudi"],
  ["fri", "Vendredi"], ["sat", "Samedi"], ["sun", "Dimanche"],
] as const;
type DayKey = (typeof DAYS)[number][0];
type Range = [string, string];
type DayState = { mode: "closed" | "allday" | "ranges"; ranges: Range[] };
type Week = Record<DayKey, DayState>;

const DEFAULT_RANGE: Range = ["08:00", "18:00"];
const closedWeek = (): Week =>
  Object.fromEntries(DAYS.map(([k]) => [k, { mode: "closed", ranges: [[...DEFAULT_RANGE] as Range] }])) as Week;

function parseHours(hours: Record<string, string> | null | undefined): Week {
  const week = closedWeek();
  if (!hours) return week;
  const keys = Object.keys(hours);
  const hasDays = keys.some((k) => (DAYS as readonly (readonly [string, string])[]).some(([d]) => d === k));
  if (!hasDays) {
    // ex. {"reception": "24/7"} : équivalent à ouvert tous les jours 24h/24
    if (keys.length > 0 && keys.every((k) => hours[k] === "24/7")) for (const [d] of DAYS) week[d] = { mode: "allday", ranges: week[d].ranges };
    return week;
  }
  for (const [d] of DAYS) {
    const v = hours[d];
    if (v === "24/7") week[d] = { mode: "allday", ranges: week[d].ranges };
    else if (typeof v === "string" && v !== "closed") {
      const ranges = v.split(",").map((r) => r.split("-")).filter((p) => p.length === 2 && /^\d\d:\d\d$/.test(p[0]) && /^\d\d:\d\d$/.test(p[1])).map((p) => [p[0], p[1]] as Range);
      if (ranges.length) week[d] = { mode: "ranges", ranges: ranges.slice(0, 2) };
    }
  }
  return week;
}

function buildHours(week: Week): Record<string, string> {
  const out: Record<string, string> = {};
  for (const [d, label] of DAYS) {
    const s = week[d];
    if (s.mode === "closed") out[d] = "closed";
    else if (s.mode === "allday") out[d] = "24/7";
    else {
      const parts = s.ranges.map(([a, b]) => {
        if (!a || !b) throw new Error(`${label} : complétez l’heure d’ouverture et de fermeture.`);
        if (a === b) throw new Error(`${label} : ouverture et fermeture identiques.`);
        return `${a}-${b}`;
      });
      out[d] = parts.join(",");
    }
  }
  return out;
}

function toggle(list: string[], value: string): string[] {
  return list.includes(value) ? list.filter((v) => v !== value) : [...list, value];
}

function Chips({ title, labels, value, onChange, disabled }: { title: string; labels: Record<string, string>; value: string[]; onChange: (v: string[]) => void; disabled?: boolean }) {
  return (
    <fieldset disabled={disabled}>
      <legend className="text-xs font-semibold uppercase tracking-wide text-slate-500">{title}</legend>
      <div className="mt-1 flex flex-wrap gap-1.5">
        {Object.entries(labels).map(([k, label]) => (
          <button key={k} type="button" aria-pressed={value.includes(k)} onClick={() => onChange(toggle(value, k))}
            className={`rounded-full border px-2.5 py-1 text-xs font-semibold disabled:opacity-40 ${value.includes(k) ? "border-slate-900 bg-slate-900 text-white" : "border-slate-300 text-slate-700"}`}>{label}</button>
        ))}
      </div>
    </fieldset>
  );
}

const input = "w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm outline-none focus:border-slate-500 disabled:bg-slate-100 disabled:text-slate-400";

export function EstablishmentEditor({
  addressId,
  category,
  onSaved,
  agentMode = false,
}: {
  /** Admin : identifiant de l'adresse. Agent : `agentScope(pendingInstallationId)`. */
  addressId: string;
  category: string;
  onSaved: () => void | Promise<void>;
  /** Pose terrain : pas de modération d'avis, catégorie lue sur l'adresse. */
  agentMode?: boolean;
}) {
  const [data, setData] = useState<AdminFiche | null>(null);
  const [draft, setDraft] = useState<MediaDraft>(emptyDraft());
  const [loadError, setLoadError] = useState("");
  const [open, setOpen] = useState(false);
  const [name, setName] = useState("");
  const [phone, setPhone] = useState("");
  const [description, setDescription] = useState("");
  const [whatsapp, setWhatsapp] = useState("");
  const [email, setEmail] = useState("");
  const [website, setWebsite] = useState("");
  const [priceRange, setPriceRange] = useState("");
  const [checkIn, setCheckIn] = useState("");
  const [checkOut, setCheckOut] = useState("");
  const [languages, setLanguages] = useState<string[]>([]);
  const [payments, setPayments] = useState<string[]>([]);
  const [amenities, setAmenities] = useState<string[]>([]);
  const [week, setWeek] = useState<Week>(closedWeek());
  const [hoursDirty, setHoursDirty] = useState(false);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState<{ kind: "ok" | "error"; text: string } | null>(null);

  const hydrate = useCallback((r: AdminFiche) => {
    setData(r);
    setDraft(toDraft(r));
    setLoadError("");
    setName(r.establishment?.business_name ?? "");
    setPhone(r.establishment?.phone ?? "");
    setDescription(r.establishment?.description ?? "");
    setWhatsapp(r.establishment?.whatsapp ?? "");
    setEmail(r.establishment?.email ?? "");
    setWebsite(r.establishment?.website ?? "");
    setPriceRange(r.establishment?.price_range?.toString() ?? "");
    setCheckIn(r.establishment?.check_in ?? "");
    setCheckOut(r.establishment?.check_out ?? "");
    setLanguages(r.establishment?.languages ?? []);
    setPayments(r.establishment?.payment_methods ?? []);
    setAmenities(r.establishment?.amenities ?? []);
    setWeek(parseHours(r.establishment?.opening_hours));
    setHoursDirty(false);
  }, []);

  useEffect(() => {
    if (category === "habitation") return;
    const ctl = new AbortController();
    (async () => {
      try {
        const token = await getAccessToken();
        if (!token) throw new Error("Session expirée.");
        hydrate(await fetchAdminFiche(token, addressId, ctl.signal));
      } catch (e) {
        if (ctl.signal.aborted || (e as { name?: string })?.name === "AbortError") return;
        setLoadError(e instanceof Error ? e.message : "Impossible de charger la fiche.");
      }
    })();
    return () => ctl.abort();
  }, [addressId, category, hydrate]);

  if (category === "habitation") {
    return <p className="mt-4 rounded-xl bg-slate-50 p-3 text-sm text-slate-600">Une habitation n’a pas de fiche de lieu : elle ne se retrouve que par son numéro. Changez d’abord sa catégorie pour créer une fiche.</p>;
  }
  if (loadError) return <p className="mt-4 rounded-xl bg-red-50 p-3 text-sm text-red-700">{loadError}</p>;
  if (!data) return <p className="mt-4 text-sm text-slate-400">Chargement des droits du forfait…</p>;

  const { can_edit_profile: canProfile, can_edit_media: canMedia } = data;
  const placeCategory = data.address?.category ?? category;
  const exists = data.establishment !== null;

  if (!canProfile) {
    return (
      <p className="mt-4 rounded-xl bg-amber-50 p-3 text-sm text-amber-800">
        Le forfait de cette adresse ne comprend pas de fiche établissement (Pro Basic ou Pro Plus) : la fiche ne peut pas être créée ni modifiée.
      </p>
    );
  }

  function setDay(d: DayKey, patch: Partial<DayState>) {
    setWeek((w) => ({ ...w, [d]: { ...w[d], ...patch } }));
    setHoursDirty(true);
  }
  function setRange(d: DayKey, i: number, j: 0 | 1, value: string) {
    setWeek((w) => {
      const ranges = w[d].ranges.map((r) => [...r] as Range);
      ranges[i][j] = value;
      return { ...w, [d]: { ...w[d], ranges } };
    });
    setHoursDirty(true);
  }
  function copyMonday() {
    setWeek((w) => ({ ...w, tue: w.mon, wed: w.mon, thu: w.mon, fri: w.mon }));
    setHoursDirty(true);
  }

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setMessage(null);
    const payload: EstablishmentPayload = {
      business_name: name, phone: phone.trim() || null,
      whatsapp: whatsapp.trim() || null, email: email.trim() || null, website: website.trim() || null,
      price_range: priceRange ? Number(priceRange) : null, languages, payment_methods: payments,
      check_in: placeCategory === "hotel" ? checkIn || null : null, check_out: placeCategory === "hotel" ? checkOut || null : null,
    };
    try {
      if (hoursDirty || !exists) payload.opening_hours = hoursDirty ? buildHours(week) : null;
    } catch (e) {
      setMessage({ kind: "error", text: e instanceof Error ? e.message : "Horaires invalides." });
      return;
    }
    if (canMedia) { payload.description = description.trim() || null; payload.amenities = amenities; }
    const draftError = validateDraft(draft);
    if (draftError) { setMessage({ kind: "error", text: draftError }); return; }
    setSaving(true);
    try {
      const token = await getAccessToken();
      if (!token) throw new Error("Session expirée.");
      await saveEstablishment(token, addressId, payload);
      const failures = await syncMedia(token, addressId, data as AdminFiche, draft);
      hydrate(await fetchAdminFiche(token, addressId));
      if (failures.length > 0) {
        setMessage({ kind: "error", text: `Fiche enregistrée, mais : ${failures.join(" · ")}` });
      } else {
        setMessage({ kind: "ok", text: "Tout est enregistré." });
        setOpen(false);
      }
      await onSaved();
    } catch (e) {
      setMessage({ kind: "error", text: e instanceof EstablishmentApiError || e instanceof Error ? e.message : "Enregistrement impossible." });
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="mt-4">
      {message && <p role="status" className={`mb-3 rounded-xl p-3 text-sm ${message.kind === "ok" ? "bg-emerald-50 text-emerald-800" : "bg-red-50 text-red-700"}`}>{message.text}</p>}
      {!open ? (
        <button type="button" onClick={() => { setMessage(null); setOpen(true); }} className="inline-flex items-center gap-2 rounded-xl border border-slate-300 px-4 py-2 text-sm font-semibold hover:bg-slate-50">
          <Pencil className="h-4 w-4" />{exists ? "Modifier la fiche" : "Créer la fiche du lieu"}
        </button>
      ) : (
        <form onSubmit={submit} className="space-y-4 rounded-2xl border border-slate-200 p-4">
          <div>
            <label className="text-xs font-semibold uppercase tracking-wide text-slate-500" htmlFor="est-name">Nom du lieu</label>
            <input id="est-name" className={input} value={name} maxLength={120} required onChange={(e) => setName(e.target.value)} />
          </div>
          <div>
            <label className="text-xs font-semibold uppercase tracking-wide text-slate-500" htmlFor="est-phone">Téléphone</label>
            <input id="est-phone" className={input} value={phone} inputMode="tel" placeholder="+224 620 00 00 00" onChange={(e) => setPhone(e.target.value)} />
          </div>

          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label className="text-xs font-semibold uppercase tracking-wide text-slate-500" htmlFor="est-wa">WhatsApp</label>
              <input id="est-wa" className={input} value={whatsapp} inputMode="tel" placeholder="+224 620 00 00 00" onChange={(e) => setWhatsapp(e.target.value)} />
            </div>
            <div>
              <label className="text-xs font-semibold uppercase tracking-wide text-slate-500" htmlFor="est-mail">E-mail</label>
              <input id="est-mail" className={input} type="email" value={email} onChange={(e) => setEmail(e.target.value)} />
            </div>
            <div>
              <label className="text-xs font-semibold uppercase tracking-wide text-slate-500" htmlFor="est-web">Site web</label>
              <input id="est-web" className={input} type="url" value={website} placeholder="https://…" onChange={(e) => setWebsite(e.target.value)} />
            </div>
            <div>
              <label className="text-xs font-semibold uppercase tracking-wide text-slate-500" htmlFor="est-price">Gamme de prix</label>
              <select id="est-price" className={input} value={priceRange} onChange={(e) => setPriceRange(e.target.value)}>
                <option value="">Non précisée</option><option value="1">$ — économique</option><option value="2">$$ — modéré</option><option value="3">$$$ — élevé</option><option value="4">$$$$ — luxe</option>
              </select>
            </div>
          </div>
          {placeCategory === "hotel" && (
            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label className="text-xs font-semibold uppercase tracking-wide text-slate-500" htmlFor="est-in">Arrivée (check-in) dès</label>
                <input id="est-in" type="time" className={input} value={checkIn} onChange={(e) => setCheckIn(e.target.value)} />
              </div>
              <div>
                <label className="text-xs font-semibold uppercase tracking-wide text-slate-500" htmlFor="est-out">Départ (check-out) avant</label>
                <input id="est-out" type="time" className={input} value={checkOut} onChange={(e) => setCheckOut(e.target.value)} />
              </div>
            </div>
          )}
          <Chips title="Paiement accepté" labels={PAYMENT_LABELS} value={payments} onChange={setPayments} />
          <Chips title="Langues parlées" labels={LANGUAGE_LABELS} value={languages} onChange={setLanguages} />
          <Chips title="Équipements" labels={AMENITY_LABELS} value={amenities} onChange={setAmenities} disabled={!canMedia} />

          <fieldset>
            <div className="flex items-center justify-between">
              <legend className="text-xs font-semibold uppercase tracking-wide text-slate-500">Horaires d’ouverture</legend>
              <button type="button" onClick={copyMonday} className="text-xs font-semibold text-sky-700 hover:underline">Copier lundi → mardi à vendredi</button>
            </div>
            <ul className="mt-2 divide-y divide-slate-100 rounded-xl border border-slate-200">
              {DAYS.map(([d, label]) => (
                <li key={d} className="flex flex-wrap items-center gap-2 p-2 text-sm">
                  <span className="w-24 font-semibold">{label}</span>
                  <select aria-label={`${label} : mode`} className="rounded-lg border border-slate-300 px-2 py-1.5" value={week[d].mode}
                    onChange={(e) => setDay(d, { mode: e.target.value as DayState["mode"] })}>
                    <option value="closed">Fermé</option>
                    <option value="allday">Ouvert 24h/24</option>
                    <option value="ranges">Horaires</option>
                  </select>
                  {week[d].mode === "ranges" && (
                    <div className="flex flex-wrap items-center gap-2">
                      {week[d].ranges.map((r, i) => (
                        <span key={i} className="inline-flex items-center gap-1">
                          <input type="time" aria-label={`${label} : ouverture`} className="rounded-lg border border-slate-300 px-2 py-1" value={r[0]} onChange={(e) => setRange(d, i, 0, e.target.value)} />
                          <span>–</span>
                          <input type="time" aria-label={`${label} : fermeture`} className="rounded-lg border border-slate-300 px-2 py-1" value={r[1]} onChange={(e) => setRange(d, i, 1, e.target.value)} />
                          {i > 0 && <button type="button" aria-label="Retirer la plage" className="text-slate-400 hover:text-red-600" onClick={() => setDay(d, { ranges: week[d].ranges.slice(0, i) })}><Trash2 className="h-4 w-4" /></button>}
                        </span>
                      ))}
                      {week[d].ranges.length < 2 && (
                        <button type="button" className="inline-flex items-center gap-1 text-xs font-semibold text-sky-700 hover:underline" onClick={() => setDay(d, { ranges: [...week[d].ranges, ["15:00", "19:00"]] })}><Plus className="h-3.5 w-3.5" />Plage</button>
                      )}
                    </div>
                  )}
                </li>
              ))}
            </ul>
            <p className="mt-1 text-xs text-slate-400">Une fermeture avant l’ouverture (ex. 18:00 → 02:00) signifie « après minuit ».</p>
          </fieldset>

          <div>
            <label className="text-xs font-semibold uppercase tracking-wide text-slate-500" htmlFor="est-desc">Description</label>
            <textarea id="est-desc" className={input} rows={3} maxLength={1000} disabled={!canMedia} value={description} onChange={(e) => setDescription(e.target.value)} />
          </div>
          <div className="border-t border-slate-100 pt-4"><MediaDraftEditor draft={draft} onChange={setDraft} /></div>
          {!canMedia && <p className="rounded-xl bg-amber-50 p-3 text-xs text-amber-800">Forfait Pro Basic : nom, téléphone, horaires, contacts, jusqu’à 10 photos et 10 tarifs. La description, l’image de couverture et les équipements sont réservés au forfait Pro Plus.</p>}

          <div className="sticky bottom-0 -mx-4 -mb-4 flex items-center gap-2 rounded-b-2xl border-t border-slate-200 bg-white/95 px-4 py-3 backdrop-blur">
            <button type="submit" disabled={saving} className="rounded-xl bg-slate-900 px-5 py-2 text-sm font-semibold text-white disabled:opacity-50">{saving ? "Enregistrement en cours…" : "Enregistrer"}</button>
            <button type="button" disabled={saving} onClick={() => { hydrate(data as AdminFiche); setOpen(false); setMessage(null); }} className="rounded-xl border border-slate-300 px-4 py-2 text-sm font-semibold">Annuler</button>
            {saving && <span className="text-xs text-slate-400">Photos et tarifs inclus, ne fermez pas la page.</span>}
          </div>
        </form>
      )}
      {!open && exists && !agentMode && (
        <FicheViewer data={data} onChanged={async () => { const t = await getAccessToken(); if (t) hydrate(await fetchAdminFiche(t, addressId)); }} />
      )}
    </div>
  );
}

"use client";
// Tarifs et photos d'un lieu, édités en brouillon dans le formulaire de la fiche :
// rien n'est envoyé au serveur avant le bouton « Enregistrer » unique (voir syncMedia).
import { useEffect, useRef, useState } from "react";
import { ImagePlus, Plus, Trash2, X } from "lucide-react";

import { ROOM_COMFORT_LABELS } from "@/features/fiche/fiche-labels";

import {
  createOffer, deleteOffer, deletePhoto, updateOffer, updatePhoto, uploadPhoto,
  type AdminFiche, type OfferPayload,
} from "../establishment-api";

export type DraftOffer = {
  key: string; id: string | null; kind: "room" | "service"; label: string; price: string; unit: string;
  capacity: string; description: string; is_active: boolean; removed: boolean; amenities: string[];
};
export type DraftPhoto = {
  key: string; id: string | null; url: string; file: File | null; caption: string; offerKey: string; removed: boolean;
};
export type MediaDraft = { offers: DraftOffer[]; photos: DraftPhoto[] };

const MAX_PHOTOS = 30;
const MAX_BYTES = 5 * 1024 * 1024;
const TYPES = ["image/jpeg", "image/png", "image/webp"];
let seq = 0;
const newKey = () => `new-${++seq}`;

export const emptyDraft = (): MediaDraft => ({ offers: [], photos: [] });

export function toDraft(f: AdminFiche): MediaDraft {
  return {
    offers: (f.offers ?? []).map((o) => ({
      key: o.id, id: o.id, kind: o.kind, label: o.label, price: o.price_amount?.toString() ?? "", unit: o.price_unit ?? "",
      capacity: o.capacity?.toString() ?? "", description: o.description ?? "", is_active: o.is_active, removed: false,
      amenities: o.amenities ?? [],
    })),
    photos: (f.photos ?? []).map((p) => ({
      key: p.id, id: p.id, url: p.url, file: null, caption: p.caption ?? "", offerKey: p.offer_id ?? "", removed: false,
    })),
  };
}

const toPayload = (o: DraftOffer): OfferPayload => {
  const digits = o.price.replace(/[\s.]/g, "");
  return {
    kind: o.kind, label: o.label.trim(), description: o.description.trim() || null,
    price_amount: digits ? Number(digits) : null, price_unit: o.unit.trim() || null,
    capacity: o.capacity ? Number(o.capacity) : null, is_active: o.is_active, amenities: o.amenities,
  };
};

export function validateDraft(d: MediaDraft): string | null {
  for (const o of d.offers) {
    if (o.removed) continue;
    if (o.label.trim().length < 2) return "Chaque tarif doit avoir un libellé (2 caractères minimum).";
    const digits = o.price.replace(/[\s.]/g, "");
    if (digits && !/^\d{1,11}$/.test(digits)) return `Prix invalide pour « ${o.label.trim()} » : chiffres uniquement.`;
  }
  if (d.photos.filter((p) => !p.removed).length > MAX_PHOTOS) return `Maximum ${MAX_PHOTOS} photos par lieu.`;
  return null;
}

/** Applique le brouillon au serveur. Retourne la liste des échecs (vide si tout est passé). */
export async function syncMedia(token: string, addressId: string, original: AdminFiche, draft: MediaDraft): Promise<string[]> {
  const errors: string[] = [];
  const attempt = async <T,>(what: string, fn: () => Promise<T>): Promise<T | null> => {
    try { return await fn(); } catch (e) { errors.push(`${what} : ${e instanceof Error ? e.message : "échec"}`); return null; }
  };
  const origOffers = new Map((original.offers ?? []).map((o) => [o.id, o]));
  const origPhotos = new Map((original.photos ?? []).map((p) => [p.id, p]));
  const idByKey = new Map<string, string>();

  for (const o of draft.offers) {
    if (o.removed) continue;
    if (o.id) { idByKey.set(o.key, o.id); continue; }
    const created = await attempt(`Tarif « ${o.label.trim()} »`, () => createOffer(token, addressId, toPayload(o)));
    if (created) idByKey.set(o.key, created.id);
  }
  for (const o of draft.offers) {
    if (o.removed || !o.id) continue;
    const before = origOffers.get(o.id);
    const p = toPayload(o);
    const same = before && before.kind === p.kind && before.label === p.label && (before.description ?? null) === p.description
      && (before.price_amount ?? null) === p.price_amount && (before.price_unit ?? null) === p.price_unit
      && (before.capacity ?? null) === p.capacity && before.is_active === p.is_active
      && JSON.stringify([...(before.amenities ?? [])].sort()) === JSON.stringify([...(p.amenities ?? [])].sort());
    if (!same) await attempt(`Tarif « ${p.label} »`, () => updateOffer(token, addressId, o.id as string, p));
  }
  for (const ph of draft.photos) {
    const offerId = ph.offerKey ? idByKey.get(ph.offerKey) ?? "" : "";
    if (ph.id) {
      if (ph.removed) { await attempt("Suppression d’une photo", () => deletePhoto(token, addressId, ph.id as string)); continue; }
      const before = origPhotos.get(ph.id);
      if (before && ((before.caption ?? "") !== ph.caption.trim() || (before.offer_id ?? "") !== offerId)) {
        await attempt("Mise à jour d’une photo", () => updatePhoto(token, addressId, ph.id as string, { caption: ph.caption.trim() || null, offer_id: offerId || null }));
      }
    } else if (ph.file && !ph.removed) {
      const file = ph.file;
      await attempt(`Photo ${file.name}`, () => uploadPhoto(token, addressId, file, ph.caption, offerId));
    }
  }
  for (const o of draft.offers) {
    if (o.removed && o.id) await attempt(`Suppression de « ${o.label.trim() || "tarif"} »`, () => deleteOffer(token, addressId, o.id as string));
  }
  return errors;
}

const field = "rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-sm outline-none focus:border-slate-500";

export function MediaDraftEditor({ draft, onChange }: { draft: MediaDraft; onChange: (d: MediaDraft) => void }) {
  const [dragging, setDragging] = useState(false);
  const [notice, setNotice] = useState("");
  const draftRef = useRef(draft);
  draftRef.current = draft;
  useEffect(() => () => { draftRef.current.photos.forEach((p) => { if (p.file) URL.revokeObjectURL(p.url); }); }, []);

  const offers = draft.offers.filter((o) => !o.removed);
  const rooms = offers.filter((o) => o.kind === "room");
  const photos = draft.photos.filter((p) => !p.removed);

  const setOffer = (key: string, patch: Partial<DraftOffer>) => onChange({ ...draft, offers: draft.offers.map((o) => (o.key === key ? { ...o, ...patch } : o)) });
  const removeOffer = (key: string) => onChange({
    offers: draft.offers.flatMap((o) => (o.key !== key ? [o] : o.id ? [{ ...o, removed: true }] : [])),
    photos: draft.photos.map((p) => (p.offerKey === key ? { ...p, offerKey: "" } : p)),
  });
  const addOffer = (kind: "room" | "service") => onChange({
    ...draft,
    offers: [...draft.offers, { key: newKey(), id: null, kind, label: "", price: "", unit: kind === "room" ? "/nuit" : "", capacity: "", description: "", is_active: true, removed: false, amenities: [] }],
  });
  const setPhoto = (key: string, patch: Partial<DraftPhoto>) => onChange({ ...draft, photos: draft.photos.map((p) => (p.key === key ? { ...p, ...patch } : p)) });
  const removePhoto = (p: DraftPhoto) => {
    if (p.file) URL.revokeObjectURL(p.url);
    onChange({ ...draft, photos: draft.photos.flatMap((x) => (x.key !== p.key ? [x] : x.id ? [{ ...x, removed: true }] : [])) });
  };

  function addFiles(list: FileList | null) {
    if (!list) return;
    const added: DraftPhoto[] = [];
    const rejected: string[] = [];
    let room = MAX_PHOTOS - photos.length;
    for (const f of Array.from(list)) {
      if (!TYPES.includes(f.type)) rejected.push(`${f.name} (format non accepté)`);
      else if (f.size > MAX_BYTES) rejected.push(`${f.name} (plus de 5 Mo)`);
      else if (room <= 0) rejected.push(`${f.name} (limite de ${MAX_PHOTOS} photos)`);
      else { room -= 1; added.push({ key: newKey(), id: null, url: URL.createObjectURL(f), file: f, caption: "", offerKey: "", removed: false }); }
    }
    setNotice(rejected.length ? `Ignoré : ${rejected.join(", ")}.` : "");
    if (added.length) onChange({ ...draft, photos: [...draft.photos, ...added] });
  }

  return (
    <div className="space-y-5">
      <section>
        <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-500">Tarifs par type</h4>
        <p className="mb-2 text-xs text-slate-400">Prix en GNF affichés sur la fiche publique et dans Viago.</p>
        <ul className="space-y-2">
          {offers.map((o) => (
            <li key={o.key} className="grid gap-2 rounded-xl border border-slate-200 bg-slate-50 p-3 sm:grid-cols-12">
              <select aria-label="Catégorie" className={`${field} sm:col-span-2`} value={o.kind} onChange={(e) => setOffer(o.key, { kind: e.target.value as "room" | "service" })}>
                <option value="room">Chambre</option><option value="service">Service</option>
              </select>
              <input aria-label="Libellé" maxLength={120} placeholder={o.kind === "room" ? "Chambre double standard" : "Petit-déjeuner"} className={`${field} sm:col-span-5`} value={o.label} onChange={(e) => setOffer(o.key, { label: e.target.value })} />
              <input aria-label="Prix en GNF" inputMode="numeric" placeholder="Prix GNF" className={`${field} sm:col-span-2`} value={o.price} onChange={(e) => setOffer(o.key, { price: e.target.value })} />
              <input aria-label="Unité" maxLength={30} placeholder="/nuit" className={`${field} sm:col-span-2`} value={o.unit} onChange={(e) => setOffer(o.key, { unit: e.target.value })} />
              <button type="button" aria-label={`Supprimer ${o.label || "ce tarif"}`} className="flex items-center justify-center text-slate-400 hover:text-red-600 sm:col-span-1" onClick={() => removeOffer(o.key)}><Trash2 className="size-4" /></button>
              <input aria-label="Description" maxLength={500} placeholder="Description (facultatif) : lit king size, vue sur mer…" className={`${field} sm:col-span-9`} value={o.description} onChange={(e) => setOffer(o.key, { description: e.target.value })} />
              <input aria-label="Capacité" inputMode="numeric" placeholder="Pers. max" className={`${field} sm:col-span-2`} value={o.capacity} onChange={(e) => setOffer(o.key, { capacity: e.target.value.replace(/\D/g, "") })} />
              <label className="flex items-center gap-1.5 text-xs text-slate-600 sm:col-span-1"><input type="checkbox" checked={o.is_active} onChange={(e) => setOffer(o.key, { is_active: e.target.checked })} />Visible</label>
              <details className="group sm:col-span-12" open={o.amenities.length > 0 && !o.id ? true : undefined}>
                <summary className="cursor-pointer list-none text-xs font-semibold text-sky-700 [&::-webkit-details-marker]:hidden">Conforts ({o.amenities.length}) <span className="text-slate-400 group-open:hidden">· afficher</span></summary>
                <div className="mt-2 flex flex-wrap gap-1.5">
                  {Object.entries(ROOM_COMFORT_LABELS).map(([k, label]) => (
                    <button key={k} type="button" aria-pressed={o.amenities.includes(k)}
                      onClick={() => setOffer(o.key, { amenities: o.amenities.includes(k) ? o.amenities.filter((v) => v !== k) : [...o.amenities, k] })}
                      className={`rounded-full border px-2.5 py-1 text-xs font-semibold ${o.amenities.includes(k) ? "border-slate-900 bg-slate-900 text-white" : "border-slate-300 bg-white text-slate-700"}`}>{label}</button>
                  ))}
                </div>
              </details>
            </li>
          ))}
          {offers.length === 0 && <li className="text-sm text-slate-400">Aucun tarif pour l’instant.</li>}
        </ul>
        <div className="mt-2 flex gap-2">
          <button type="button" onClick={() => addOffer("room")} className="inline-flex items-center gap-1 rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-semibold hover:bg-slate-50"><Plus className="size-3.5" />Chambre</button>
          <button type="button" onClick={() => addOffer("service")} className="inline-flex items-center gap-1 rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-semibold hover:bg-slate-50"><Plus className="size-3.5" />Service</button>
        </div>
      </section>

      <section>
        <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-500">Photos ({photos.length}/{MAX_PHOTOS})</h4>
        <p className="mb-2 text-xs text-slate-400">JPEG, PNG ou WebP, 5 Mo maximum. Associez une photo à un type de chambre pour l’afficher sous son tarif.</p>
        <div
          className={`flex flex-wrap items-center gap-2 rounded-xl border border-dashed p-3 transition-colors ${dragging ? "border-sky-500 bg-sky-50" : "border-slate-300"}`}
          onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
          onDragLeave={() => setDragging(false)}
          onDrop={(e) => { e.preventDefault(); setDragging(false); addFiles(e.dataTransfer.files); }}
        >
          <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold hover:bg-slate-50">
            <ImagePlus className="size-4" />Choisir des photos
            <input type="file" multiple accept="image/jpeg,image/png,image/webp" className="sr-only" onChange={(e) => { addFiles(e.target.files); e.target.value = ""; }} />
          </label>
          <span className="text-xs text-slate-400">ou glissez-les ici · plusieurs à la fois</span>
        </div>
        {notice && <p role="alert" className="mt-2 text-xs text-amber-700">{notice}</p>}
        {photos.length > 0 && (
          <ul className="mt-3 grid grid-cols-2 gap-3 pb-16 lg:grid-cols-3">
            {photos.map((p) => (
              <li key={p.key} className="relative overflow-hidden rounded-xl border border-slate-200 bg-white">
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img src={p.url} alt={p.caption || "Photo du lieu"} className="h-28 w-full object-cover" />
                {!p.id && <span className="absolute left-2 top-2 rounded-full bg-sky-600 px-2 py-0.5 text-[10px] font-bold text-white">Nouvelle</span>}
                <button type="button" aria-label="Retirer la photo" onClick={() => removePhoto(p)} className="absolute right-2 top-2 flex size-6 items-center justify-center rounded-full bg-black/60 text-white hover:bg-red-600"><X className="size-3.5" /></button>
                <div className="space-y-1 p-2">
                  <input aria-label="Légende de la photo" maxLength={140} placeholder="Légende" className={`${field} w-full`} value={p.caption} onChange={(e) => setPhoto(p.key, { caption: e.target.value })} />
                  <label className="block text-[10px] font-semibold uppercase tracking-wide text-slate-500">Associée à
                    <select aria-label="Type de chambre" className={`${field} mt-0.5 w-full normal-case`} value={p.offerKey} onChange={(e) => setPhoto(p.key, { offerKey: e.target.value })}>
                      <option value="">Photo générale</option>
                      {rooms.map((o) => <option key={o.key} value={o.key}>{o.label.trim() || "Chambre sans nom"}</option>)}
                    </select>
                  </label>
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}

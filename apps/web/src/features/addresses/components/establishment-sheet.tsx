"use client";
// Fiche publique d'un lieu : statut ouvert/fermé, appel, puis onglets (aperçu, chambres/tarifs, avis, infos).
import { useCallback, useEffect, useState } from "react";
import { BadgeCheck, Clock, Copy, MessageCircle, Navigation, Phone, Share2, X } from "lucide-react";

import { getAccessToken } from "@/lib/supabase/browser";
import { computeOpenState, hoursRows, type OpeningHours } from "@/features/viago/opening-hours";
import { deleteReview, fetchFiche, reportReview, saveReview, type Fiche } from "@/features/fiche/fiche-api";
import { Stars } from "@/features/fiche/fiche-sections";
import { FicheTabs } from "@/features/fiche/fiche-tabs";

const CHIP: Record<string, string> = {
  open: "bg-emerald-100 text-emerald-800",
  closing: "bg-amber-100 text-amber-800",
  closed: "bg-red-100 text-red-700",
  unknown: "bg-slate-100 text-slate-600",
};

export function EstablishmentSheet({
  number,
  name,
  phone,
  openingHours,
  description,
  coverUrl,
  categoryLabel,
  accessNote,
  verified,
  navigateHref,
  onClose,
}: {
  number: string;
  name: string;
  phone: string | null;
  openingHours: OpeningHours;
  description: string | null;
  coverUrl: string | null;
  categoryLabel: string;
  accessNote: string | null;
  verified: boolean;
  navigateHref: string;
  onClose: () => void;
}) {
  const open = computeOpenState(openingHours);
  const rows = hoursRows(openingHours);
  const [fiche, setFiche] = useState<Fiche | null>(null);
  const [token, setToken] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(async (signal?: AbortSignal) => {
    let t: string | null = null;
    try { t = (await getAccessToken()) ?? null; } catch { t = null; }
    setToken(t);
    try { setFiche(await fetchFiche(number, { token: t, signal })); } catch { /* fiche enrichie indisponible : on garde l'essentiel */ }
  }, [number]);

  useEffect(() => {
    const ctl = new AbortController();
    void load(ctl.signal);
    return () => ctl.abort();
  }, [load]);

  // Échap ferme la fiche ; le défilement de la page derrière est bloqué tant qu'elle est ouverte.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") onClose(); };
    document.addEventListener("keydown", onKey);
    const previous = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => { document.removeEventListener("keydown", onKey); document.body.style.overflow = previous; };
  }, [onClose]);

  const flash = (text: string) => { setNotice(text); window.setTimeout(() => setNotice(null), 2200); };
  const copyNumber = async () => {
    try { await navigator.clipboard.writeText(number); flash("Numéro copié"); } catch { flash(number); }
  };
  const share = async () => {
    const url = window.location.href;
    try {
      if (typeof navigator.share === "function") await navigator.share({ title: name, text: `${name} — Adresse GN ${number}`, url });
      else { await navigator.clipboard.writeText(url); flash("Lien copié"); }
    } catch { /* partage annulé */ }
  };
  const whatsapp = fiche?.establishment.whatsapp ? fiche.establishment.whatsapp.replace(/[^\d]/g, "") : "";

  const needToken = () => { if (!token) throw new Error("Connectez-vous pour continuer."); return token; };
  const cover = fiche?.photos[0]?.url ?? coverUrl;

  const descriptionNode = description ? <p className="text-sm leading-relaxed text-slate-700">{description}</p> : null;
  const hoursNode = rows.length > 0 ? (
    <section className="rounded-2xl border border-slate-200 px-4 py-3">
      <h3 className="flex items-center gap-2 text-sm font-semibold text-slate-800"><Clock className="size-4 text-slate-500" />Horaires d’ouverture</h3>
      <ul className="mt-2 text-sm">
        {rows.map((r) => (
          <li key={r.key} className={`flex justify-between py-1 ${r.today ? "font-bold text-slate-900" : "text-slate-600"}`}>
            <span>{r.label}</span><span>{r.text}</span>
          </li>
        ))}
      </ul>
    </section>
  ) : null;

  // z-index au-dessus des couches de la carte (Leaflet monte jusqu'à 1000).
  return (
    <div className="fixed inset-0 z-[2000] flex items-end justify-center sm:items-center" role="dialog" aria-modal="true" aria-label={`Fiche : ${name}`}>
      <button type="button" aria-label="Fermer la fiche" onClick={onClose} className="absolute inset-0 bg-black/50 backdrop-blur-[2px]" />
      <div className="relative max-h-[90dvh] w-full max-w-lg overflow-y-auto overscroll-contain rounded-t-[28px] bg-white shadow-2xl sm:rounded-[28px]">
        {cover && (
          // eslint-disable-next-line @next/next/no-img-element
          <img src={cover} alt="" className="h-48 w-full rounded-t-[28px] object-cover" />
        )}
        <div className="sticky top-0 z-10 flex items-start justify-between gap-3 bg-white/95 px-5 pb-2 pt-5 backdrop-blur">
          <div className="min-w-0">
            <h2 className="text-xl font-extrabold leading-tight text-slate-900">{name}</h2>
            <p className="mt-1 flex flex-wrap items-center gap-x-1.5 text-[13px] text-slate-600">
              {fiche && fiche.rating.count > 0 && fiche.rating.average !== null && (
                <span className="inline-flex items-center gap-1.5"><b className="text-slate-900">{fiche.rating.average.toFixed(1)}</b><Stars value={fiche.rating.average} className="size-3.5" />({fiche.rating.count})<span aria-hidden>·</span></span>
              )}
              <span>{categoryLabel}</span>
              {fiche?.establishment.price_range ? <span className="font-semibold text-slate-700"><span aria-hidden>· </span>{"$".repeat(fiche.establishment.price_range)}</span> : null}
            </p>
            <div className="mt-2 flex flex-wrap items-center gap-2">
              <span className={`inline-block rounded-full px-2.5 py-1 text-xs font-bold ${CHIP[open.state]}`}>{open.label}</span>
              {(verified || fiche?.verified) && (
                <span className="inline-flex items-center gap-1 rounded-full bg-sky-100 px-2.5 py-1 text-xs font-bold text-sky-800"><BadgeCheck className="size-3.5" />Vérifié</span>
              )}
            </div>
          </div>
          <button type="button" onClick={onClose} aria-label="Fermer" className="flex size-9 shrink-0 items-center justify-center rounded-full bg-slate-100 text-slate-700"><X className="size-5" /></button>
        </div>

        <div className="space-y-4 px-5 pb-8">
          <div className="flex gap-2">
            <a href={navigateHref} className="flex flex-[2] items-center justify-center gap-2 rounded-2xl bg-[#0b5d8f] px-3 py-3 text-sm font-bold text-white hover:opacity-90"><Navigation className="size-4" />Itinéraire</a>
            {phone ? (
              <a href={`tel:${phone}`} className="flex flex-1 flex-col items-center justify-center gap-0.5 rounded-2xl border border-slate-200 py-2 text-[11px] font-semibold text-slate-800 hover:bg-slate-50"><Phone className="size-4" />Appeler</a>
            ) : (
              <span className="flex flex-1 flex-col items-center justify-center gap-0.5 rounded-2xl border border-slate-100 py-2 text-[11px] font-semibold text-slate-300"><Phone className="size-4" />Appeler</span>
            )}
            {whatsapp && (
              <a href={`https://wa.me/${whatsapp}`} target="_blank" rel="noopener noreferrer" className="flex flex-1 flex-col items-center justify-center gap-0.5 rounded-2xl border border-slate-200 py-2 text-[11px] font-semibold text-slate-800 hover:bg-slate-50"><MessageCircle className="size-4" />WhatsApp</a>
            )}
            <button type="button" onClick={() => { void share(); }} className="flex flex-1 flex-col items-center justify-center gap-0.5 rounded-2xl border border-slate-200 py-2 text-[11px] font-semibold text-slate-800 hover:bg-slate-50"><Share2 className="size-4" />Partager</button>
          </div>

          <section className="rounded-2xl border border-slate-200 px-4 py-3">
            <button type="button" onClick={() => { void copyNumber(); }} aria-label="Copier le numéro Adresse GN" className="flex w-full items-center justify-between gap-3 text-left">
              <span className="min-w-0">
                <span className="block text-[11px] font-semibold uppercase tracking-wide text-slate-500">Adresse GN</span>
                <span className="font-mono text-[15px] font-bold text-slate-900">{number}</span>
              </span>
              <Copy className="size-4 shrink-0 text-slate-500" />
            </button>
            {accessNote && <p className="mt-2 border-t border-slate-100 pt-2 text-[13px] text-slate-700"><span className="font-semibold">Accès : </span>{accessNote}</p>}
          </section>
          {notice && <p className="text-center text-xs font-semibold text-emerald-700" role="status">{notice}</p>}

          {fiche ? (
            <div className="-mt-4">
              <FicheTabs
                fiche={fiche}
                placeName={name}
                overview={<>{descriptionNode}{hoursNode}</>}
                reviews={{
                  loggedIn: token !== null,
                  loginHint: <>Connectez-vous à votre compte Adresse GN pour noter ce lieu.</>,
                  onSubmit: async (rating, comment) => { await saveReview(number, needToken(), rating, comment); await load(); },
                  onDelete: async () => { await deleteReview(number, needToken()); await load(); },
                  onReport: async (id) => { await reportReview(id, needToken()); },
                }}
              />
            </div>
          ) : (
            <>
              {descriptionNode}
              {hoursNode}
              {!phone && !description && rows.length === 0 && (
                <p className="text-sm text-slate-500">Cet établissement n’a pas encore renseigné de détails.</p>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  );
}

"use client";
// Fiche d'un lieu Adresse GN (façon Google Maps) : statut ouvert/fermé, horaires, téléphone, numéro, itinéraire.
import { useCallback, useEffect, useMemo, useState } from "react";
import { BadgeCheck, ChevronDown, Clock, Copy, MessageCircle, Navigation, Phone, Share2, X } from "lucide-react";
import { computeOpenState, hoursRows, type OpeningHours } from "@/features/viago/opening-hours";
import { deleteReview, fetchFiche, reportReview, saveReview, type Fiche } from "@/features/fiche/fiche-api";
import { getAccessToken } from "@/lib/supabase/browser";
import { FicheTabs } from "@/features/fiche/fiche-tabs";
import { Stars } from "@/features/fiche/fiche-sections";

type Detail = {
  public_number: string; name: string | null; business_name: string | null; category: string | null;
  verification_level: string | null; access_point_note: string | null; phone: string | null;
  opening_hours: OpeningHours; description: string | null; cover_url: string | null;
};
type Props = { number: string; title: string; sub?: string; goLabel: string; onGo: () => void; onClose: () => void };

const CATEGORY_FR: Record<string, string> = {
  hotel: "Hôtel", restaurant: "Restaurant", bar: "Bar", commerce: "Commerce", entreprise: "Entreprise",
  administration: "Administration", ecole: "École", sante: "Santé", pharmacie: "Pharmacie",
  banque: "Banque", tourisme: "Tourisme",
};

const CHIP: Record<string, string> = {
  open: "bg-emerald-100 text-emerald-800", closing: "bg-amber-100 text-amber-800",
  closed: "bg-red-100 text-red-700", unknown: "bg-slate-100 text-slate-600",
};

export default function ViagoPlaceSheet({ number, title, sub, goLabel, onGo, onClose }: Props) {
  const [detail, setDetail] = useState<Detail | null>(null);
  const [failed, setFailed] = useState(false);
  const [showHours, setShowHours] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [fiche, setFiche] = useState<Fiche | null>(null);

  const [token, setToken] = useState<string | null>(null);

  const loadFiche = useCallback(async (signal?: AbortSignal) => {
    let t: string | null = null;
    try { t = (await getAccessToken()) ?? null; } catch { t = null; }
    setToken(t);
    try { setFiche(await fetchFiche(number, { token: t, url: `/viago-mobile/api/fiche/${encodeURIComponent(number)}`, signal })); } catch { /* fiche indisponible */ }
  }, [number]);

  useEffect(() => {
    const ctl = new AbortController();
    setFiche(null);
    void loadFiche(ctl.signal);
    return () => ctl.abort();
  }, [loadFiche]);

  const needToken = () => { if (!token) throw new Error("Connectez-vous pour continuer."); return token; };

  useEffect(() => {
    const ctl = new AbortController();
    setDetail(null); setFailed(false);
    fetch(`/viago-mobile/api/address/${encodeURIComponent(number)}`, { headers: { Accept: "application/json" }, cache: "no-store", signal: ctl.signal })
      .then((r) => r.json())
      .then((d: { status?: string; result?: Detail | null }) => { if (d.status === "found" && d.result) setDetail(d.result); else setFailed(true); })
      .catch((e: unknown) => { if ((e as { name?: string })?.name !== "AbortError") setFailed(true); });
    return () => ctl.abort();
  }, [number]);

  const open = useMemo(() => (detail ? computeOpenState(detail.opening_hours) : null), [detail]);
  const rows = useMemo(() => (detail ? hoursRows(detail.opening_hours) : []), [detail]);
  const name = detail?.business_name || detail?.name || title;
  const shownSub = sub?.replace(/\s·\s[A-Z]{2,5}\d*-[A-Z0-9-]+$/i, "");
  const categoryText = detail?.category ? (CATEGORY_FR[detail.category] ?? null) : null;
  const subLine = shownSub && categoryText && !shownSub.toLowerCase().includes(categoryText.toLowerCase())
    ? `${categoryText} · ${shownSub}`
    : (shownSub || categoryText);
  const whatsapp = fiche?.establishment.whatsapp ? fiche.establishment.whatsapp.replace(/[^\d]/g, "") : "";

  const flash = (text: string) => { setNotice(text); window.setTimeout(() => setNotice(null), 2200); };
  const copyNumber = async () => {
    try { await navigator.clipboard.writeText(number); flash("Numéro copié"); } catch { flash(number); }
  };
  const share = async () => {
    const text = `${name} — Adresse GN ${number}`;
    try {
      if (typeof navigator.share === "function") await navigator.share({ title: name, text });
      else { await navigator.clipboard.writeText(text); flash("Copié"); }
    } catch { /* partage annule */ }
  };

  return (
    <div className="pointer-events-auto absolute inset-x-0 bottom-0 z-[575] mx-auto max-w-[520px] max-h-[82dvh] overflow-y-auto rounded-t-[28px] bg-white pb-[calc(2.5rem+env(safe-area-inset-bottom,0px))] shadow-[0_-8px_30px_rgba(10,30,50,0.3)]" role="dialog" aria-label={`Fiche : ${name}`}>
      {(fiche?.photos[0]?.url ?? detail?.cover_url) && (
        // eslint-disable-next-line @next/next/no-img-element
        <img src={fiche?.photos[0]?.url ?? detail?.cover_url ?? ""} alt="" className="h-36 w-full rounded-t-[28px] object-cover" />
      )}
      <div className="sticky top-0 z-10 bg-white px-4 pb-2 pt-3">
        {!(fiche?.photos[0]?.url ?? detail?.cover_url) && <div className="mx-auto mb-2 h-1.5 w-10 rounded-full bg-slate-300" aria-hidden="true" />}
        <div className="flex items-start justify-between gap-2">
          <div className="min-w-0">
            <p className="text-xl font-extrabold leading-tight text-slate-900">{name}</p>
            {subLine && <p className="mt-0.5 text-[13px] text-slate-500">{subLine}</p>}
            {fiche && fiche.rating.count > 0 && fiche.rating.average !== null && (
              <p className="mt-1 flex items-center gap-1.5 text-[13px] text-slate-600"><span className="font-bold text-slate-900">{fiche.rating.average.toFixed(1)}</span><Stars value={fiche.rating.average} className="size-3.5" />({fiche.rating.count}){fiche.establishment.price_range ? <span className="ml-1 font-semibold text-slate-700">· {"$".repeat(fiche.establishment.price_range)}</span> : null}</p>
            )}
          </div>
          <button type="button" onClick={onClose} aria-label="Fermer la fiche" className="flex size-9 shrink-0 items-center justify-center rounded-full bg-slate-100 text-slate-700"><X className="size-5" /></button>
        </div>
      </div>
      <div className="px-4">

        <div className="mt-2 flex flex-wrap items-center gap-2">
          {open && <span className={`rounded-full px-2.5 py-1 text-[12px] font-bold ${CHIP[open.state]}`}>{open.label}</span>}
          {detail?.verification_level === "verified" && (
            <span className="inline-flex items-center gap-1 rounded-full bg-sky-100 px-2.5 py-1 text-[12px] font-bold text-sky-800"><BadgeCheck className="size-3.5" />Vérifié</span>
          )}
          {!detail && !failed && <span className="text-[12px] text-slate-400">Chargement de la fiche…</span>}
        </div>

        <div className="mt-3 flex gap-2">
          <button type="button" onClick={onGo} className="flex flex-[2] items-center justify-center gap-2 rounded-2xl bg-[#0b5d8f] px-3 py-3 text-[14px] font-bold text-white active:opacity-80"><Navigation className="size-4" />{goLabel}</button>
          {detail?.phone ? (
            <a href={`tel:${detail.phone}`} className="flex flex-1 flex-col items-center justify-center gap-0.5 rounded-2xl border border-slate-200 py-2 text-[11px] font-semibold text-slate-800 active:bg-slate-100"><Phone className="size-4" />Appeler</a>
          ) : <span className="flex flex-1 flex-col items-center justify-center gap-0.5 rounded-2xl border border-slate-100 py-2 text-[11px] font-semibold text-slate-300"><Phone className="size-4" />Appeler</span>}
          {whatsapp && (
            <a href={`https://wa.me/${whatsapp}`} target="_blank" rel="noopener noreferrer" className="flex flex-1 flex-col items-center justify-center gap-0.5 rounded-2xl border border-slate-200 py-2 text-[11px] font-semibold text-slate-800 active:bg-slate-100"><MessageCircle className="size-4" />WhatsApp</a>
          )}
          <button type="button" onClick={() => { void share(); }} className="flex flex-1 flex-col items-center justify-center gap-0.5 rounded-2xl border border-slate-200 py-2 text-[11px] font-semibold text-slate-800 active:bg-slate-100"><Share2 className="size-4" />Partager</button>
        </div>

        {(() => {
          const descriptionNode = detail?.description ? <p className="text-[14px] leading-snug text-slate-700">{detail.description}</p> : null;
          const hoursNode = rows.length > 0 ? (
            <div className="rounded-2xl border border-slate-200">
              <button type="button" onClick={() => setShowHours((v) => !v)} aria-expanded={showHours} className="flex w-full items-center gap-2 px-3 py-3 text-left text-[14px] font-semibold text-slate-800">
                <Clock className="size-4 text-slate-500" /><span className="flex-1">Horaires d’ouverture</span><ChevronDown className={`size-4 text-slate-500 transition-transform ${showHours ? "rotate-180" : ""}`} />
              </button>
              {showHours && (
                <ul className="border-t border-slate-100 px-3 py-2 text-[13px]">
                  {rows.map((r) => (
                    <li key={r.key} className={`flex justify-between py-1 ${r.today ? "font-bold text-slate-900" : "text-slate-600"}`}><span>{r.label}</span><span>{r.text}</span></li>
                  ))}
                </ul>
              )}
            </div>
          ) : null;
          const addressNode = (
            <section className="rounded-2xl border border-slate-200 px-3 py-3">
              <button type="button" onClick={() => { void copyNumber(); }} aria-label="Copier le numéro Adresse GN" className="flex w-full items-center justify-between text-left">
                <span><span className="block text-[11px] font-semibold uppercase tracking-wide text-slate-500">Adresse GN</span><span className="font-mono text-[15px] font-bold text-slate-900">{number}</span></span>
                <Copy className="size-4 text-slate-500" />
              </button>
              {detail?.access_point_note && <p className="mt-2 border-t border-slate-100 pt-2 text-[13px] text-slate-700"><span className="font-semibold">Accès : </span>{detail.access_point_note}</p>}
            </section>
          );
          if (fiche) {
            return (
              <>
              <div className="mt-3">{addressNode}</div>
              <FicheTabs
                fiche={fiche}
                placeName={name}
                overview={<>{descriptionNode}{hoursNode}</>}
                reviews={{
                  loggedIn: Boolean(token),
                  onSubmit: async (rating, comment) => { await saveReview(number, needToken(), rating, comment, true); await loadFiche(); },
                  onDelete: async () => { await deleteReview(number, needToken(), true); await loadFiche(); },
                  onReport: async (id) => { await reportReview(id, needToken(), true); },
                  loginHint: <>Connectez-vous à votre compte Adresse GN pour noter ce lieu. <a href="/login" className="font-semibold text-[#0b5d8f] underline">Se connecter</a></>,
                }}
              />
              </>
            );
          }
          return <div className="mt-4 space-y-3">{addressNode}{descriptionNode}{hoursNode}</div>;
        })()}

        {failed && <p className="mt-3 text-[12px] text-slate-500">Détails indisponibles pour le moment — l’itinéraire reste possible.</p>}
        {notice && <p className="mt-2 text-center text-[12px] font-semibold text-emerald-700" role="status">{notice}</p>}
      </div>
    </div>
  );
}

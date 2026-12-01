"use client";
// Blocs d'affichage partagés de la fiche d'un lieu (page web et Viago) : photos, tarifs, infos, avis.
import { useState } from "react";
import { ChevronRight, Flag, Globe, Mail, MessageCircle, Phone, Star, X } from "lucide-react";

import { AMENITY_LABELS, LANGUAGE_LABELS, PAYMENT_LABELS, PRICE_RANGE_LABELS } from "./fiche-labels";
import { formatPrice, type Fiche, type FicheEstablishment, type FicheOffer, type FichePhoto, type FicheRating, type FicheReview } from "./fiche-api";

export function Stars({ value, className = "size-4" }: { value: number; className?: string }) {
  return (
    <span className="inline-flex" role="img" aria-label={`${value.toFixed(1)} sur 5`}>
      {[1, 2, 3, 4, 5].map((i) => (
        <Star key={i} className={`${className} ${value >= i - 0.25 ? "fill-amber-400 text-amber-400" : value >= i - 0.75 ? "fill-amber-200 text-amber-400" : "text-slate-300"}`} />
      ))}
    </span>
  );
}

export function PhotoStrip({ photos }: { photos: FichePhoto[] }) {
  const [open, setOpen] = useState<number | null>(null);
  if (photos.length === 0) return null;
  return (
    <>
      <div className="-mx-4 flex snap-x gap-2 overflow-x-auto px-4 pb-1">
        {photos.map((p, i) => (
          <button key={p.id} type="button" onClick={() => setOpen(i)} className="relative h-28 w-40 shrink-0 snap-start overflow-hidden rounded-xl bg-slate-100">
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src={p.url} alt={p.caption ?? "Photo du lieu"} loading="lazy" className="size-full object-cover" />
            {p.caption && <span className="absolute inset-x-0 bottom-0 bg-gradient-to-t from-black/70 to-transparent px-2 pb-1.5 pt-5 text-left text-[11px] font-semibold text-white">{p.caption}</span>}
          </button>
        ))}
      </div>
      {open !== null && <Lightbox photos={photos} index={open} onIndex={setOpen} onClose={() => setOpen(null)} />}
    </>
  );
}

function Lightbox({ photos, index, onIndex, onClose }: { photos: FichePhoto[]; index: number; onIndex: (i: number) => void; onClose: () => void }) {
  const p = photos[index];
  return (
    <div className="fixed inset-0 z-[3000] flex flex-col bg-black/95" role="dialog" aria-modal="true" aria-label="Photo en grand">
      <div className="flex items-center justify-between px-4 py-3 text-sm text-white">
        <span>{index + 1} / {photos.length}</span>
        <button type="button" onClick={onClose} aria-label="Fermer" className="flex size-9 items-center justify-center rounded-full bg-white/15"><X className="size-5" /></button>
      </div>
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img src={p.url} alt={p.caption ?? "Photo du lieu"} className="min-h-0 flex-1 object-contain" />
      <div className="flex items-center justify-between gap-3 px-4 py-4 text-white">
        <button type="button" disabled={index === 0} onClick={() => onIndex(index - 1)} className="rounded-full bg-white/15 px-4 py-2 text-sm font-semibold disabled:opacity-30">Précédente</button>
        <p className="min-w-0 flex-1 truncate text-center text-sm">{p.caption}</p>
        <button type="button" disabled={index === photos.length - 1} onClick={() => onIndex(index + 1)} className="rounded-full bg-white/15 px-4 py-2 text-sm font-semibold disabled:opacity-30">Suivante</button>
      </div>
    </div>
  );
}

export function OffersSection({ offers, photos }: { offers: FicheOffer[]; photos: FichePhoto[] }) {
  const [lightbox, setLightbox] = useState<{ list: FichePhoto[]; i: number } | null>(null);
  if (offers.length === 0) return null;
  const rooms = offers.filter((o) => o.kind === "room");
  const services = offers.filter((o) => o.kind !== "room");
  const block = (title: string, list: FicheOffer[]) => list.length > 0 && (
    <div>
      <h4 className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">{title}</h4>
      <ul className="mt-1 divide-y divide-slate-100 rounded-2xl border border-slate-200">
        {list.map((o) => {
          const own = photos.filter((p) => p.offer_id === o.id);
          return (
            <li key={o.id} className="px-3 py-3">
              <div className="flex items-start justify-between gap-3">
                <div className="min-w-0">
                  <p className="text-sm font-bold text-slate-900">{o.label}</p>
                  {o.capacity && <p className="text-xs text-slate-500">{o.capacity} pers. max</p>}
                  {o.description && <p className="mt-0.5 text-[13px] leading-snug text-slate-600">{o.description}</p>}
                </div>
                <p className="shrink-0 text-right text-sm font-extrabold text-slate-900">{formatPrice(o.price_amount, o.currency, o.price_unit)}</p>
              </div>
              {own.length > 0 && (
                <div className="mt-2 flex gap-1.5 overflow-x-auto">
                  {own.map((p, i) => (
                    <button key={p.id} type="button" onClick={() => setLightbox({ list: own, i })} className="size-14 shrink-0 overflow-hidden rounded-lg bg-slate-100">
                      {/* eslint-disable-next-line @next/next/no-img-element */}
                      <img src={p.url} alt={p.caption ?? o.label} loading="lazy" className="size-full object-cover" />
                    </button>
                  ))}
                </div>
              )}
            </li>
          );
        })}
      </ul>
    </div>
  );
  return (
    <section className="space-y-3">
      <h3 className="text-sm font-semibold text-slate-800">Tarifs</h3>
      {block("Chambres", rooms)}
      {block(rooms.length > 0 ? "Services" : "Prestations", services)}
      {lightbox && <Lightbox photos={lightbox.list} index={lightbox.i} onIndex={(i) => setLightbox({ list: lightbox.list, i })} onClose={() => setLightbox(null)} />}
    </section>
  );
}

export function InfoSection({ est, hideAmenities = false }: { est: FicheEstablishment; hideAmenities?: boolean }) {
  const chips = (title: string, labels: Record<string, string>, values: string[]) => values.length > 0 && (
    <div>
      <h4 className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">{title}</h4>
      <div className="mt-1 flex flex-wrap gap-1.5">
        {values.map((v) => <span key={v} className="rounded-full bg-slate-100 px-2.5 py-1 text-xs font-semibold text-slate-700">{labels[v] ?? v}</span>)}
      </div>
    </div>
  );
  const wa = est.whatsapp ? `https://wa.me/${est.whatsapp.replace(/\D/g, "")}` : null;
  const links = [
    est.phone && { href: `tel:${est.phone}`, label: est.phone, icon: Phone },
    wa && { href: wa, label: "WhatsApp", icon: MessageCircle },
    est.email && { href: `mailto:${est.email}`, label: "E-mail", icon: Mail },
    est.website && { href: est.website, label: "Site web", icon: Globe },
  ].filter(Boolean) as { href: string; label: string; icon: typeof Globe }[];
  const any = links.length || est.phone || est.check_in || est.check_out || (!hideAmenities && est.amenities.length) || est.payment_methods.length || est.languages.length || est.price_range;
  if (!any) return null;
  return (
    <section className="space-y-3">
      {links.length > 0 && (
        <ul className="divide-y divide-slate-100 rounded-2xl border border-slate-200">
          {links.map(({ href, label, icon: Icon }) => (
            <li key={label}><a href={href} target={href.startsWith("tel:") ? undefined : "_blank"} rel="noopener noreferrer" className="flex items-center gap-3 px-3 py-3 text-[14px] font-semibold text-slate-800 active:bg-slate-50"><Icon className="size-4 text-[#0b5d8f]" /><span className="min-w-0 flex-1 truncate">{label}</span><ChevronRight className="size-4 text-slate-300" /></a></li>
          ))}
        </ul>
      )}
      {est.price_range && (
        <p className="text-sm text-slate-700"><span className="font-bold text-slate-900">{PRICE_RANGE_LABELS[est.price_range]}</span> <span className="text-slate-400">{"$".repeat(4 - est.price_range)}</span> · gamme de prix</p>
      )}
      {(est.check_in || est.check_out) && (
        <div className="grid grid-cols-2 gap-2">
          {est.check_in && <div className="rounded-2xl bg-slate-50 px-3 py-2"><p className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">Arrivée</p><p className="text-sm font-bold text-slate-900">dès {est.check_in}</p></div>}
          {est.check_out && <div className="rounded-2xl bg-slate-50 px-3 py-2"><p className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">Départ</p><p className="text-sm font-bold text-slate-900">avant {est.check_out}</p></div>}
        </div>
      )}
      {!hideAmenities && chips("Équipements", AMENITY_LABELS, est.amenities)}
      {chips("Paiement accepté", PAYMENT_LABELS, est.payment_methods)}
      {chips("Langues parlées", LANGUAGE_LABELS, est.languages)}
    </section>
  );
}

export function RatingSummary({ rating }: { rating: FicheRating }) {
  if (rating.count === 0) return <p className="text-sm text-slate-500">Pas encore d’avis. Soyez le premier à noter ce lieu.</p>;
  return (
    <div className="flex items-center gap-4">
      <div className="text-center">
        <p className="text-4xl font-extrabold leading-none text-slate-900">{rating.average?.toFixed(1)}</p>
        <Stars value={rating.average ?? 0} className="mt-1 size-3.5" />
        <p className="mt-0.5 text-[11px] text-slate-500">{rating.count} avis</p>
      </div>
      <ul className="min-w-0 flex-1 space-y-0.5" aria-label="Répartition des notes">
        {[5, 4, 3, 2, 1].map((n) => {
          const c = rating.histogram[String(n)] ?? 0;
          return (
            <li key={n} className="flex items-center gap-2 text-[11px] text-slate-500">
              <span className="w-2">{n}</span>
              <span className="h-1.5 flex-1 overflow-hidden rounded-full bg-slate-100"><span className="block h-full rounded-full bg-amber-400" style={{ width: `${(c / rating.count) * 100}%` }} /></span>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

function ReviewItem({ r, onReport }: { r: FicheReview; onReport?: (id: string) => Promise<void> }) {
  const [reported, setReported] = useState(false);
  const date = new Date(r.created_at).toLocaleDateString("fr-FR", { day: "numeric", month: "short", year: "numeric" });
  return (
    <li className="py-3">
      <div className="flex items-center justify-between gap-2">
        <p className="text-sm font-semibold text-slate-900">{r.mine ? "Votre avis" : r.author}</p>
        <p className="text-[11px] text-slate-400">{date}{r.edited ? " · modifié" : ""}</p>
      </div>
      <Stars value={r.rating} className="mt-0.5 size-3.5" />
      {r.comment && <p className="mt-1 text-[13px] leading-snug text-slate-700">{r.comment}</p>}
      {r.owner_reply && (
        <div className="mt-2 rounded-xl bg-slate-50 px-3 py-2">
          <p className="text-[11px] font-bold text-slate-600">Réponse de l&apos;établissement</p>
          <p className="mt-0.5 text-[13px] leading-snug text-slate-700">{r.owner_reply}</p>
        </div>
      )}
      {!r.mine && onReport && (
        <button type="button" disabled={reported} onClick={() => { void onReport(r.id).then(() => setReported(true)).catch(() => undefined); }} className="mt-1 inline-flex items-center gap-1 text-[11px] font-semibold text-slate-400 hover:text-red-600 disabled:text-slate-400">
          <Flag className="size-3" />{reported ? "Signalé, merci" : "Signaler"}
        </button>
      )}
    </li>
  );
}

export function ReviewsSection({
  fiche, loggedIn, onSubmit, onDelete, onReport, loginHint,
}: {
  fiche: Fiche; loggedIn: boolean;
  onSubmit?: (rating: number, comment: string) => Promise<void>;
  onDelete?: () => Promise<void>;
  onReport?: (id: string) => Promise<void>;
  loginHint?: React.ReactNode;
}) {
  const mine = fiche.my_review;
  const [editing, setEditing] = useState(false);
  const [rating, setRating] = useState(mine?.rating ?? 0);
  const [comment, setComment] = useState(mine?.comment ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!onSubmit) return;
    if (rating < 1) { setError("Choisissez une note de 1 à 5 étoiles."); return; }
    setBusy(true); setError("");
    try { await onSubmit(rating, comment); setEditing(false); }
    catch (err) { setError(err instanceof Error ? err.message : "Envoi impossible."); }
    finally { setBusy(false); }
  }

  return (
    <section className="space-y-3">
      <h3 className="text-sm font-semibold text-slate-800">Avis</h3>
      <RatingSummary rating={fiche.rating} />
      {onSubmit && loggedIn && !editing && (
        <button type="button" onClick={() => { setRating(mine?.rating ?? 0); setComment(mine?.comment ?? ""); setEditing(true); }} className="w-full rounded-2xl border border-slate-200 px-3 py-2.5 text-sm font-semibold text-slate-800 active:bg-slate-100">
          {mine ? "Modifier mon avis" : "Noter ce lieu"}
        </button>
      )}
      {onSubmit && !loggedIn && loginHint && <p className="rounded-2xl bg-slate-50 px-3 py-2 text-[13px] text-slate-600">{loginHint}</p>}
      {editing && (
        <form onSubmit={submit} className="space-y-2 rounded-2xl border border-slate-200 p-3">
          <div className="flex gap-1" role="radiogroup" aria-label="Votre note">
            {[1, 2, 3, 4, 5].map((i) => (
              <button key={i} type="button" role="radio" aria-checked={rating === i} aria-label={`${i} étoile${i > 1 ? "s" : ""}`} onClick={() => setRating(i)}>
                <Star className={`size-8 ${rating >= i ? "fill-amber-400 text-amber-400" : "text-slate-300"}`} />
              </button>
            ))}
          </div>
          <textarea value={comment} onChange={(e) => setComment(e.target.value)} maxLength={1000} rows={3} placeholder="Votre expérience (facultatif)" className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm outline-none focus:border-slate-500" />
          {error && <p className="text-xs text-red-600" role="alert">{error}</p>}
          <div className="flex gap-2">
            <button type="submit" disabled={busy} className="rounded-xl bg-slate-900 px-4 py-2 text-sm font-semibold text-white disabled:opacity-50">{busy ? "Envoi…" : "Publier"}</button>
            <button type="button" disabled={busy} onClick={() => setEditing(false)} className="rounded-xl border border-slate-300 px-4 py-2 text-sm font-semibold">Annuler</button>
            {mine && onDelete && <button type="button" disabled={busy} onClick={() => { setBusy(true); void onDelete().then(() => setEditing(false)).catch((err) => setError(err instanceof Error ? err.message : "Suppression impossible.")).finally(() => setBusy(false)); }} className="ml-auto text-xs font-semibold text-red-600">Supprimer</button>}
          </div>
        </form>
      )}
      {fiche.reviews.length > 0 && (
        <ul className="divide-y divide-slate-100">{fiche.reviews.map((r) => <ReviewItem key={r.id} r={r} onReport={onReport} />)}</ul>
      )}
    </section>
  );
}

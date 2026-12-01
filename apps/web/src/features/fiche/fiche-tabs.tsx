"use client";
// Fiche d'un lieu en onglets (Aperçu · Chambres/Tarifs · Avis · Infos) avec détail par type de chambre.
// Partagée par Viago et la page publique ; l'hôte fournit l'Aperçu (description, horaires…) et les actions d'avis.
import { useState } from "react";
import { ArrowLeft, BedDouble, ChevronRight, MessageCircle, Phone, Users } from "lucide-react";

import { AMENITY_LABELS, ROOM_COMFORT_LABELS } from "./fiche-labels";
import { formatPrice, type Fiche, type FicheOffer } from "./fiche-api";
import { InfoSection, PhotoStrip, ReviewsSection, Stars } from "./fiche-sections";

type ReviewActions = {
  loggedIn: boolean;
  onSubmit?: (rating: number, comment: string) => Promise<void>;
  onDelete?: () => Promise<void>;
  onReport?: (id: string) => Promise<void>;
  loginHint?: React.ReactNode;
  extra?: React.ReactNode;
};

type Props = {
  fiche: Fiche;
  overview?: React.ReactNode;
  footer?: React.ReactNode;
  reviews: ReviewActions;
  /** Nom du lieu, utilisé dans le message de demande de réservation. */
  placeName: string;
};

const Chip = ({ children, muted = false }: { children: React.ReactNode; muted?: boolean }) => (
  <span className={`rounded-full px-2.5 py-1 text-xs font-semibold ${muted ? "bg-slate-50 text-slate-500" : "bg-slate-100 text-slate-700"}`}>{children}</span>
);

function fromPrice(offers: FicheOffer[]): string | null {
  const prices = offers.map((o) => o.price_amount).filter((p): p is number => p !== null);
  if (prices.length === 0) return null;
  const min = Math.min(...prices);
  const o = offers.find((x) => x.price_amount === min);
  return formatPrice(min, o?.currency ?? "GNF", o?.price_unit ?? null);
}

function OfferRow({ offer, thumb, onOpen }: { offer: FicheOffer; thumb: string | null; onOpen: () => void }) {
  const comforts = (offer.amenities ?? []).slice(0, 3).map((a) => ROOM_COMFORT_LABELS[a] ?? a);
  return (
    <li>
      <button type="button" onClick={onOpen} className="flex w-full items-center gap-3 px-3 py-3 text-left active:bg-slate-50">
        <span className="flex size-16 shrink-0 items-center justify-center overflow-hidden rounded-xl bg-gradient-to-br from-slate-100 to-slate-200 text-slate-400">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          {thumb ? <img src={thumb} alt="" loading="lazy" className="size-full object-cover" /> : <BedDouble className="size-6" />}
        </span>
        <span className="min-w-0 flex-1">
          <span className="block truncate text-sm font-bold text-slate-900">{offer.label}</span>
          {offer.capacity && <span className="flex items-center gap-1 text-xs text-slate-500"><Users className="size-3" />{offer.capacity} pers. max</span>}
          {comforts.length > 0 && <span className="mt-0.5 block truncate text-xs text-slate-400">{comforts.join(" · ")}</span>}
        </span>
        <span className="shrink-0 text-right">
          <span className="block text-sm font-extrabold text-slate-900">{formatPrice(offer.price_amount, offer.currency, null)}</span>
          {offer.price_unit && <span className="block text-[11px] text-slate-500">{offer.price_unit}</span>}
        </span>
        <ChevronRight className="size-4 shrink-0 text-slate-300" />
      </button>
    </li>
  );
}

function RoomDetail({ fiche, offer, placeName, onBack, onPick }: { fiche: Fiche; offer: FicheOffer; placeName: string; onBack: () => void; onPick: (o: FicheOffer) => void }) {
  const est = fiche.establishment;
  const photos = fiche.photos.filter((p) => p.offer_id === offer.id);
  const others = fiche.offers.filter((o) => o.id !== offer.id);
  const otherRooms = others.filter((o) => o.kind === "room");
  const otherServices = others.filter((o) => o.kind !== "room");
  const message = `Bonjour, je souhaite réserver : ${offer.label}${offer.price_amount !== null ? ` (${formatPrice(offer.price_amount, offer.currency, offer.price_unit)})` : ""} à ${placeName}. Message envoyé depuis Adresse GN.`;
  const wa = est.whatsapp ? `https://wa.me/${est.whatsapp.replace(/\D/g, "")}?text=${encodeURIComponent(message)}` : null;
  return (
    <div className="space-y-4">
      <button type="button" onClick={onBack} className="inline-flex items-center gap-1.5 text-[13px] font-semibold text-slate-600 active:text-slate-900"><ArrowLeft className="size-4" />{offer.kind === "room" ? "Toutes les chambres" : "Tous les tarifs"}</button>
      {photos.length > 0 ? <PhotoStrip photos={photos} /> : (
        <div className="flex h-28 items-center justify-center rounded-2xl bg-gradient-to-br from-slate-100 to-slate-200 text-slate-400"><BedDouble className="size-8" /></div>
      )}
      <div>
        <h3 className="text-lg font-extrabold leading-tight text-slate-900">{offer.label}</h3>
        <p className="mt-1 text-xl font-extrabold text-[#0b5d8f]">{formatPrice(offer.price_amount, offer.currency, offer.price_unit)}</p>
        {offer.capacity && <p className="mt-0.5 flex items-center gap-1 text-[13px] text-slate-500"><Users className="size-3.5" />{offer.capacity} personne{offer.capacity > 1 ? "s" : ""} maximum</p>}
      </div>
      {offer.description && <p className="text-[14px] leading-snug text-slate-700">{offer.description}</p>}
      {(offer.amenities ?? []).length > 0 && (
        <div>
          <h4 className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">Conforts de la chambre</h4>
          <div className="mt-1.5 flex flex-wrap gap-1.5">{(offer.amenities ?? []).map((a) => <Chip key={a}>{ROOM_COMFORT_LABELS[a] ?? a}</Chip>)}</div>
        </div>
      )}
      {(est.check_in || est.check_out) && (
        <p className="text-[13px] text-slate-600">{est.check_in && <>Arrivée dès <b>{est.check_in}</b></>}{est.check_in && est.check_out && " · "}{est.check_out && <>départ avant <b>{est.check_out}</b></>}</p>
      )}
      {(wa || est.phone) && (
        <a href={wa ?? `tel:${est.phone}`} target={wa ? "_blank" : undefined} rel="noopener noreferrer" className="flex items-center justify-center gap-2 rounded-2xl bg-[#0b5d8f] px-4 py-3 text-[14px] font-bold text-white active:opacity-80">
          {wa ? <MessageCircle className="size-4" /> : <Phone className="size-4" />}{wa ? "Demander la réservation sur WhatsApp" : "Appeler pour réserver"}
        </a>
      )}
      {others.length > 0 && (
        <div className="space-y-3 border-t border-slate-100 pt-4">
          {otherRooms.length > 0 && (
            <div>
              <h4 className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">Autres chambres</h4>
              <ul className="mt-1 divide-y divide-slate-100 rounded-2xl border border-slate-200">
                {otherRooms.map((o) => <OfferRow key={o.id} offer={o} thumb={fiche.photos.find((p) => p.offer_id === o.id)?.url ?? null} onOpen={() => onPick(o)} />)}
              </ul>
            </div>
          )}
          {otherServices.length > 0 && (
            <div>
              <h4 className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">Services</h4>
              <ul className="mt-1 divide-y divide-slate-100 rounded-2xl border border-slate-200">
                {otherServices.map((o) => <OfferRow key={o.id} offer={o} thumb={fiche.photos.find((p) => p.offer_id === o.id)?.url ?? null} onOpen={() => onPick(o)} />)}
              </ul>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

export function FicheTabs({ fiche, overview, footer, reviews, placeName }: Props) {
  const est = fiche.establishment;
  const hasOffers = fiche.offers.length > 0;
  const hasInfo = Boolean(est.phone || est.amenities.length || est.whatsapp || est.email || est.website || est.languages.length || est.payment_methods.length || est.price_range || est.check_in || est.check_out);
  const offersLabel = fiche.category === "hotel" ? "Chambres" : "Tarifs";
  const tabs = [
    { id: "overview", label: "Aperçu" },
    ...(hasOffers ? [{ id: "offers", label: offersLabel }] : []),
    { id: "reviews", label: fiche.rating.count > 0 ? `Avis (${fiche.rating.count})` : "Avis" },
    ...(hasInfo || footer ? [{ id: "info", label: "Infos" }] : []),
  ];
  const [tab, setTab] = useState("overview");
  const [selected, setSelected] = useState<FicheOffer | null>(null);
  const rooms = fiche.offers.filter((o) => o.kind === "room");
  const services = fiche.offers.filter((o) => o.kind !== "room");
  const from = fromPrice(fiche.offers);
  const thumb = (o: FicheOffer) => fiche.photos.find((p) => p.offer_id === o.id)?.url ?? null;

  return (
    <div className="mt-4">
      <div role="tablist" className="-mx-4 flex gap-1 overflow-x-auto border-b border-slate-200 px-4">
        {tabs.map((t) => (
          <button key={t.id} type="button" role="tab" aria-selected={tab === t.id} onClick={() => { setTab(t.id); setSelected(null); }}
            className={`shrink-0 border-b-2 px-3 py-2.5 text-[13px] font-bold transition-colors ${tab === t.id ? "border-[#0b5d8f] text-[#0b5d8f]" : "border-transparent text-slate-500"}`}>{t.label}</button>
        ))}
      </div>

      <div className="space-y-4 pt-4" role="tabpanel">
        {tab === "overview" && (
          <>
            {fiche.verified && (
              <p className="inline-flex items-center gap-1.5 rounded-full bg-emerald-50 px-3 py-1 text-xs font-bold text-emerald-700">
                <span aria-hidden>✓</span> Établissement vérifié
              </p>
            )}
            {fiche.rating.count > 0 && fiche.rating.average !== null && (
              <button type="button" onClick={() => setTab("reviews")} className="flex items-center gap-2 text-left">
                <span className="text-lg font-extrabold text-slate-900">{fiche.rating.average.toFixed(1)}</span><Stars value={fiche.rating.average} /><span className="text-xs text-slate-500">{fiche.rating.count} avis</span>
              </button>
            )}
            {overview}
            <PhotoStrip photos={fiche.photos} />
            {est.amenities.length > 0 && (
              <div>
                <h4 className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">Équipements</h4>
                <div className="mt-1.5 flex flex-wrap gap-1.5">{est.amenities.map((a) => <Chip key={a}>{AMENITY_LABELS[a] ?? a}</Chip>)}</div>
              </div>
            )}
            {hasOffers && (
              <button type="button" onClick={() => setTab("offers")} className="flex w-full items-center justify-between rounded-2xl border border-slate-200 px-3 py-3 text-left active:bg-slate-50">
                <span><span className="block text-sm font-bold text-slate-900">{rooms.length > 0 ? `${rooms.length} type${rooms.length > 1 ? "s" : ""} de chambre` : "Tarifs"}</span>{from && <span className="text-xs text-slate-500">à partir de {from}</span>}</span>
                <ChevronRight className="size-4 text-slate-400" />
              </button>
            )}
          </>
        )}

        {tab === "offers" && (selected ? (
          <RoomDetail fiche={fiche} offer={selected} placeName={placeName} onBack={() => setSelected(null)} onPick={setSelected} />
        ) : (
          <div className="space-y-4">
            {rooms.length > 0 && (
              <div>
                <h4 className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">Chambres</h4>
                <ul className="mt-1 divide-y divide-slate-100 rounded-2xl border border-slate-200">{rooms.map((o) => <OfferRow key={o.id} offer={o} thumb={thumb(o)} onOpen={() => setSelected(o)} />)}</ul>
              </div>
            )}
            {services.length > 0 && (
              <div>
                <h4 className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">{rooms.length > 0 ? "Services" : "Prestations"}</h4>
                <ul className="mt-1 divide-y divide-slate-100 rounded-2xl border border-slate-200">{services.map((o) => <OfferRow key={o.id} offer={o} thumb={thumb(o)} onOpen={() => setSelected(o)} />)}</ul>
              </div>
            )}
            <p className="text-[11px] text-slate-400">Prix indicatifs en {fiche.offers[0]?.currency ?? "GNF"}, à confirmer auprès de l’établissement.</p>
          </div>
        ))}

        {tab === "reviews" && (
          <>
            <ReviewsSection fiche={fiche} loggedIn={reviews.loggedIn} onSubmit={reviews.onSubmit} onDelete={reviews.onDelete} onReport={reviews.onReport} loginHint={reviews.loginHint} />
            {reviews.extra}
          </>
        )}

        {tab === "info" && (
          <>
            <InfoSection est={est} />
            {footer}
          </>
        )}
      </div>
    </div>
  );
}

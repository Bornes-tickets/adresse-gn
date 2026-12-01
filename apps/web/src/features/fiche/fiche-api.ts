// Fiche enrichie publique d'un lieu : tarifs, photos, avis. Lecture sans connexion, notes avec connexion.
export type FicheOffer = {
  id: string; kind: "room" | "service"; label: string; description: string | null; price_amount: number | null;
  price_unit: string | null; currency: string; capacity: number | null; sort_order: number; is_active: boolean;
  amenities: string[];
};
export type FichePhoto = { id: string; url: string; caption: string | null; offer_id: string | null; sort_order: number };
export type FicheReview = { id: string; rating: number; comment: string | null; created_at: string; edited: boolean; author: string; mine: boolean; owner_reply?: string | null; owner_reply_at?: string | null };
export type FicheRating = { average: number | null; count: number; histogram: Record<string, number> };
export type FicheEstablishment = {
  business_name: string; phone: string | null; opening_hours: Record<string, string> | null; description: string | null;
  cover_url: string | null; whatsapp: string | null; email: string | null; website: string | null; languages: string[];
  payment_methods: string[]; amenities: string[]; price_range: number | null; rating_avg: number | null; rating_count: number; check_in: string | null; check_out: string | null;
};
export type Fiche = {
  category: string; verified?: boolean; establishment: FicheEstablishment; offers: FicheOffer[]; photos: FichePhoto[];
  rating: FicheRating; reviews: FicheReview[]; my_review: { id: string; rating: number; comment: string | null; status: string } | null;
};

const API_BASE_URL = (process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000").replace(/\/$/, "");
const base = (number: string) => `${API_BASE_URL}/api/v1/addresses/${encodeURIComponent(number)}`;
/** Viago passe par son proxy (`/viago-mobile/api/fiche`) : même contrat, autre préfixe. */
const VIAGO_PROXY = "/viago-mobile/api/fiche";

export class FicheError extends Error {
  status: number;
  constructor(message: string, status: number) { super(message); this.name = "FicheError"; this.status = status; }
}

async function json<T>(response: Response): Promise<T> {
  let body: unknown = null;
  try { body = await response.json(); } catch { /* corps vide */ }
  if (!response.ok) {
    const b = (body ?? {}) as { detail?: string };
    throw new FicheError(b.detail ?? "Une erreur est survenue.", response.status);
  }
  return body as T;
}

/** `url` permet de passer par le proxy de Viago ; sinon appel direct à l'API. */
export async function fetchFiche(number: string, opts: { token?: string | null; url?: string; signal?: AbortSignal } = {}): Promise<Fiche | null> {
  const response = await fetch(opts.url ?? `${base(number)}/fiche/`, {
    headers: { Accept: "application/json", ...(opts.token ? { Authorization: `Bearer ${opts.token}` } : {}) },
    cache: "no-store", signal: opts.signal,
  });
  if (response.status === 404) return null;
  return json<Fiche>(response);
}

export async function saveReview(number: string, token: string, rating: number, comment: string, viago = false) {
  return json<{ my_review: Fiche["my_review"]; rating: FicheRating }>(await fetch(viago ? `${VIAGO_PROXY}/${encodeURIComponent(number)}/review` : `${base(number)}/review/`, {
    method: "PUT", headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
    body: JSON.stringify({ rating, comment: comment.trim() || null }),
  }));
}

export async function deleteReview(number: string, token: string, viago = false) {
  return json<{ rating: FicheRating }>(await fetch(viago ? `${VIAGO_PROXY}/${encodeURIComponent(number)}/review` : `${base(number)}/review/`, { method: "DELETE", headers: { Authorization: `Bearer ${token}` } }));
}

export async function reportReview(reviewId: string, token: string, viago = false) {
  return json<{ ok: boolean }>(await fetch(viago ? `${VIAGO_PROXY}/reviews/${encodeURIComponent(reviewId)}/report` : `${API_BASE_URL}/api/v1/addresses/reviews/${encodeURIComponent(reviewId)}/report/`, {
    method: "POST", headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` }, body: "{}",
  }));
}

export function formatPrice(amount: number | null, currency: string, unit: string | null): string {
  if (amount === null) return "Sur demande";
  const n = new Intl.NumberFormat("fr-FR").format(amount).replace(/ | /g, " ");
  return `${n} ${currency}${unit ? ` ${unit}` : ""}`;
}

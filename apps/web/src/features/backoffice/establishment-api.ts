// Fiche d'un lieu (établissement) : lecture et enregistrement par l'administration.
// Fichier séparé de api.ts pour ne pas mélanger avec les autres évolutions du back-office.
import type { FicheOffer, FichePhoto, FicheRating, FicheReview } from "@/features/fiche/fiche-api";
const API_BASE_URL = (
  process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000"
).replace(/\/$/, "");

export type EstablishmentRecord = {
  id: string;
  business_name: string;
  phone: string | null;
  opening_hours: Record<string, string> | null;
  description: string | null;
  cover_url: string | null;
  whatsapp: string | null;
  email: string | null;
  website: string | null;
  languages: string[];
  payment_methods: string[];
  amenities: string[];
  price_range: number | null;
  rating_avg: number | null;
  rating_count: number;
  check_in: string | null;
  check_out: string | null;
};

export type EstablishmentResponse = {
  address: { status: string; category: string; visibility: string };
  establishment: EstablishmentRecord | null;
  can_edit_profile: boolean;
  can_edit_media: boolean;
  max_offers?: number | null;
  max_photos?: number | null;
};

export type EstablishmentPayload = {
  business_name?: string;
  phone?: string | null;
  opening_hours?: Record<string, string> | null;
  description?: string | null;
  cover_url?: string | null;
  whatsapp?: string | null;
  email?: string | null;
  website?: string | null;
  languages?: string[];
  payment_methods?: string[];
  amenities?: string[];
  price_range?: number | null;
  check_in?: string | null;
  check_out?: string | null;
};

export class EstablishmentApiError extends Error {
  status: number;
  field: string | null;
  constructor(message: string, status: number, field: string | null = null) {
    super(message);
    this.name = "EstablishmentApiError";
    this.status = status;
    this.field = field;
  }
}

async function call<T>(token: string, addressId: string, init: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(
      `${API_BASE_URL}/api/v1/backoffice/addresses/${encodeURIComponent(addressId)}/establishment/`,
      {
        ...init,
        headers: {
          Accept: "application/json",
          Authorization: `Bearer ${token}`,
          ...(init.body ? { "Content-Type": "application/json" } : {}),
        },
        cache: "no-store",
      },
    );
  } catch (e) {
    if ((e as { name?: string })?.name === "AbortError") throw e; // annulation volontaire : pas une panne réseau
    throw new EstablishmentApiError("Impossible de joindre le service Adresse GN.", 0);
  }
  let payload: unknown = null;
  try { payload = await response.json(); } catch { /* corps vide */ }
  if (!response.ok) {
    const body = (payload ?? {}) as { detail?: string; message?: string; field?: string };
    throw new EstablishmentApiError(body.detail ?? body.message ?? "Une erreur est survenue.", response.status, body.field ?? null);
  }
  if (payload === null) throw new EstablishmentApiError("Réponse invalide du serveur.", response.status);
  return payload as T;
}

export function fetchEstablishment(token: string, addressId: string, signal?: AbortSignal) {
  if (isAgent(addressId) || isOwner(addressId)) return fetchAdminFiche(token, addressId, signal) as Promise<EstablishmentResponse>;
  return call<EstablishmentResponse>(token, addressId, { method: "GET", signal });
}

export function saveEstablishment(token: string, addressId: string, payload: EstablishmentPayload) {
  if (isOwner(addressId)) return adminRequest<EstablishmentResponse>(token, `@owner/addresses/${ownerId(addressId)}/establishment/`, { method: "PATCH", body: JSON.stringify(payload) });
  if (isAgent(addressId)) return adminRequest<EstablishmentResponse>(token, `${base(addressId)}/`, { method: "PUT", body: JSON.stringify(payload) });
  return call<EstablishmentResponse>(token, addressId, { method: "PUT", body: JSON.stringify(payload) });
}

// --- Tarifs, photos, avis (forfait Pro Plus) -------------------------------------------------

export type AdminReview = FicheReview & { status: "published" | "hidden"; hidden_reason: string | null };
export type AdminFiche = EstablishmentResponse & {
  offers?: FicheOffer[];
  photos?: FichePhoto[];
  rating?: FicheRating;
  reviews?: AdminReview[];
  can_reply_reviews?: boolean;
  verified?: boolean;
};
export type OfferPayload = Partial<Pick<FicheOffer, "kind" | "label" | "description" | "price_amount" | "price_unit" | "capacity" | "sort_order" | "is_active" | "amenities">>;

async function adminRequest<T>(token: string, path: string, init: RequestInit = {}): Promise<T> {
  let response: Response;
  const isForm = typeof FormData !== "undefined" && init.body instanceof FormData;
  try {
    let url = `${API_BASE_URL}/api/v1/backoffice/${path}`;
    const extra: Record<string, string> = {};
    if (path.startsWith("@owner/")) {
      url = `${API_BASE_URL}/api/v1/owner/${path.slice(7)}`;
    } else if (path.startsWith("@agent/")) {
      // La catégorie choisie par l'agent passe en paramètre d'URL (pas d'en-tête : pas de préconnexion CORS).
      const [category, ...rest] = path.slice(7).split("/");
      url = `${API_BASE_URL}/api/v1/agent/${rest.join("/")}`;
      if (category && category !== "-") url += `?category=${category}`;
    }
    response = await fetch(url, {
      ...init,
      headers: {
        Accept: "application/json",
        ...extra,
        Authorization: `Bearer ${token}`,
        ...(init.body && !isForm ? { "Content-Type": "application/json" } : {}),
      },
      cache: "no-store",
    });
  } catch (e) {
    if ((e as { name?: string })?.name === "AbortError") throw e;
    throw new EstablishmentApiError("Impossible de joindre le service Adresse GN.", 0);
  }
  if (response.status === 204) return undefined as T;
  let payload: unknown = null;
  try { payload = await response.json(); } catch { /* corps vide */ }
  if (!response.ok) {
    const body = (payload ?? {}) as { detail?: string; message?: string; field?: string };
    throw new EstablishmentApiError(body.detail ?? body.message ?? "Une erreur est survenue.", response.status, body.field ?? null);
  }
  return payload as T;
}

/** Identifiant « agent:<intervention> » : même formulaire, routes de l'agent (limitées à sa pose et au forfait). */
const AGENT_PREFIX = "agent:";
export const agentScope = (pendingInstallationId: string, category = "") => `${AGENT_PREFIX}${category || "-"}:${pendingInstallationId}`;
const isAgent = (id: string) => id.startsWith(AGENT_PREFIX);
/** Identifiant « owner:<adresse> » : même formulaire, routes du propriétaire (ses adresses, droits de son forfait). */
const OWNER_PREFIX = "owner:";
export const ownerScope = (addressId: string) => `${OWNER_PREFIX}${addressId}`;
const isOwner = (id: string) => id.startsWith(OWNER_PREFIX);
const ownerId = (id: string) => encodeURIComponent(id.slice(OWNER_PREFIX.length));
const agentParts = (id: string) => { const [category, pending] = id.slice(AGENT_PREFIX.length).split(":"); return { category, pending: pending ?? "" }; };
const base = (id: string) => (isOwner(id) ? `@owner/addresses/${ownerId(id)}/fiche` : isAgent(id) ? `@agent/${encodeURIComponent(agentParts(id).category)}/tasks/${encodeURIComponent(agentParts(id).pending)}/fiche` : `addresses/${encodeURIComponent(id)}`);
export const fetchAdminFiche = (t: string, id: string, signal?: AbortSignal) => adminRequest<AdminFiche>(t, isAgent(id) || isOwner(id) ? `${base(id)}/` : `${base(id)}/fiche/`, { signal });
export const replyToReview = (t: string, addressId: string, reviewId: string, reply: string | null) =>
  adminRequest<{ ok: boolean }>(t, `${base(ownerScope(addressId))}/reviews/${reviewId}/reply/`, reply === null ? { method: "DELETE" } : { method: "PUT", body: JSON.stringify({ reply }) });
export const createOffer = (t: string, id: string, p: OfferPayload) => adminRequest<FicheOffer>(t, `${base(id)}/offers/`, { method: "POST", body: JSON.stringify(p) });
export const updateOffer = (t: string, id: string, offerId: string, p: OfferPayload) => adminRequest<FicheOffer>(t, `${base(id)}/offers/${offerId}/`, { method: "PUT", body: JSON.stringify(p) });
export const deleteOffer = (t: string, id: string, offerId: string) => adminRequest<void>(t, `${base(id)}/offers/${offerId}/`, { method: "DELETE" });
export const uploadPhoto = (t: string, id: string, file: File, caption: string, offerId: string) => {
  const form = new FormData();
  form.append("file", file);
  if (caption.trim()) form.append("caption", caption.trim());
  if (offerId) form.append("offer_id", offerId);
  return adminRequest<FichePhoto>(t, `${base(id)}/photos/`, { method: "POST", body: form });
};
export const updatePhoto = (t: string, id: string, photoId: string, p: { caption?: string | null; offer_id?: string | null }) => adminRequest<{ ok: boolean }>(t, `${base(id)}/photos/${photoId}/`, { method: "PUT", body: JSON.stringify(p) });
export const deletePhoto = (t: string, id: string, photoId: string) => adminRequest<void>(t, `${base(id)}/photos/${photoId}/`, { method: "DELETE" });
export const moderateReview = (t: string, reviewId: string, status: "published" | "hidden", reason?: string) => adminRequest<{ status: string }>(t, `reviews/${reviewId}/`, { method: "PATCH", body: JSON.stringify({ status, reason: reason ?? null }) });

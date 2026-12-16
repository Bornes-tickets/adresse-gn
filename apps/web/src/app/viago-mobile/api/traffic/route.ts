import { NextRequest } from "next/server";
import { clientKey } from "@/features/viago/client-key";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

// Mesures de vitesse anonymes (opt-in). On ne garde rien ici : validation puis transfert au service de routage.
// Aucun journal, aucun identifiant, aucune IP transmise.

type Probe = { lng: number; lat: number; kmh: number; hdg: number };

function num(value: unknown, low: number, high: number): number | null {
  return typeof value === "number" && Number.isFinite(value) && value >= low && value <= high ? value : null;
}

function parse(value: unknown): { profile: "car" | "motorcycle"; samples: Probe[] } | null {
  if (!value || typeof value !== "object" || Array.isArray(value)) return null;
  const body = value as Record<string, unknown>;
  if (body.profile !== "car" && body.profile !== "motorcycle") return null;
  if (!Array.isArray(body.samples)) return null;
  const samples: Probe[] = [];
  for (const item of body.samples.slice(0, 40)) {
    if (!item || typeof item !== "object") continue;
    const s = item as Record<string, unknown>;
    const lng = num(s.lng, -15.2, -7.6);
    const lat = num(s.lat, 7.1, 12.8);
    const kmh = num(s.kmh, 0, 130);
    const hdg = num(s.hdg, 0, 360);
    if (lng === null || lat === null || kmh === null || hdg === null) continue;
    samples.push({ lng, lat, kmh, hdg });
  }
  return samples.length ? { profile: body.profile, samples } : null;
}

export async function POST(request: NextRequest): Promise<Response> {
  const allowedHosts = new Set<string>(
    (process.env.VIAGO_ALLOWED_ORIGIN_HOSTS ?? "").split(",").map((v) => v.trim().toLowerCase()).filter(Boolean),
  );
  const requestHost = request.headers.get("host");
  if (requestHost) allowedHosts.add(requestHost.toLowerCase());
  const origin = request.headers.get("origin");
  if (origin) {
    let originHost = "";
    try {
      originHost = new URL(origin).host.toLowerCase();
    } catch {
      originHost = "";
    }
    if (!allowedHosts.has(originHost)) return new Response(null, { status: 403 });
  }
  if (!request.headers.get("content-type")?.includes("application/json")) return new Response(null, { status: 415 });
  const length = Number(request.headers.get("content-length") ?? "0");
  if (!Number.isFinite(length) || length > 8192) return new Response(null, { status: 413 });

  let body: ReturnType<typeof parse> = null;
  try {
    const raw = await request.text();
    if (raw.length > 8192) return new Response(null, { status: 413 });
    body = parse(JSON.parse(raw));
  } catch {
    return new Response(null, { status: 400 });
  }
  if (!body) return new Response(null, { status: 400 });

  const base = process.env.VIAGO_ROUTING_API_BASE_URL;
  const token = process.env.VIAGO_STAGING_BEARER_TOKEN;
  // Même règle que pour l'itinéraire : seul le service de routage local reçoit le jeton.
  if (!base || !token || /[\r\n]/.test(token) || base !== "http://127.0.0.1:18765") {
    return new Response(null, { status: 204 });
  }
  try {
    await fetch(`${base}/viago-staging/api/traffic/`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}`, "X-Forwarded-Proto": "https", "X-Viago-Client": clientKey(request, token) },
      body: JSON.stringify(body),
      cache: "no-store",
      redirect: "manual",
      signal: AbortSignal.timeout(8000),
    });
  } catch {
    /* mesure perdue : sans importance */
  }
  return new Response(null, { status: 204 });
}

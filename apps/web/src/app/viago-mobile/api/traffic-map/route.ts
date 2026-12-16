import { NextRequest } from "next/server";
import { clientKey } from "@/features/viago/client-key";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

// Trafic mesuré dans une zone : transfert en lecture seule vers le service de routage. Aucune donnée personnelle.

function bound(value: string | null, low: number, high: number): number | null {
  if (value === null) return null;
  const n = Number(value);
  return Number.isFinite(n) && n >= low && n <= high ? n : null;
}

const EMPTY = { type: "FeatureCollection", features: [] };

export async function GET(request: NextRequest): Promise<Response> {
  const p = request.nextUrl.searchParams;
  const w = bound(p.get("w"), -15.2, -7.6);
  const e = bound(p.get("e"), -15.2, -7.6);
  const s = bound(p.get("s"), 7.1, 12.8);
  const n = bound(p.get("n"), 7.1, 12.8);
  if (w === null || e === null || s === null || n === null || !(w < e) || !(s < n) || e - w > 0.5 || n - s > 0.5) {
    return Response.json(EMPTY, { status: 400 });
  }
  const base = process.env.VIAGO_ROUTING_API_BASE_URL;
  const token = process.env.VIAGO_STAGING_BEARER_TOKEN;
  if (!base || !token || /[\r\n]/.test(token) || base !== "http://127.0.0.1:18765") {
    return Response.json(EMPTY, { headers: { "Cache-Control": "no-store" } });
  }
  try {
    const response = await fetch(`${base}/viago-staging/api/traffic/map/?w=${w}&s=${s}&e=${e}&n=${n}`, {
      headers: { Accept: "application/json", Authorization: `Bearer ${token}`, "X-Forwarded-Proto": "https", "X-Viago-Client": clientKey(request, token) },
      cache: "no-store",
      redirect: "manual",
      signal: AbortSignal.timeout(8000),
    });
    const text = await response.text();
    if (!response.ok || text.length > 1_500_000 || !response.headers.get("content-type")?.includes("application/json")) {
      return Response.json(EMPTY, { headers: { "Cache-Control": "no-store" } });
    }
    return new Response(text, { headers: { "Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store" } });
  } catch {
    return Response.json(EMPTY, { headers: { "Cache-Control": "no-store" } });
  }
}

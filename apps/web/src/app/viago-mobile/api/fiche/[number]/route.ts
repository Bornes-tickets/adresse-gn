import { NextRequest } from "next/server";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

type Context = { params: Promise<{ number: string }> };

// Fiche enrichie (tarifs, photos, avis) d'un lieu, en lecture seule pour Viago.
export async function GET(request: NextRequest, context: Context): Promise<Response> {
  const { number } = await context.params;
  if (!/^[A-Za-z0-9-]{6,80}$/.test(number)) {
    return Response.json({ detail: "Invalid address number." }, { status: 400 });
  }
  const base = (process.env.VIAGO_ADDRESS_API_BASE_URL ?? "https://adresse-gn-api.onrender.com").replace(/\/+$/, "");
  try {
    const upstream = await fetch(`${base}/api/v1/addresses/${encodeURIComponent(number)}/fiche/`, {
      headers: { Accept: "application/json", ...(request.headers.get("authorization") ? { Authorization: request.headers.get("authorization") as string } : {}) },
      cache: "no-store",
      signal: AbortSignal.timeout(15000),
    });
    const body = await upstream.text();
    return new Response(body.length > 1_000_000 ? "{}" : body, {
      status: upstream.status,
      headers: { "Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store" },
    });
  } catch {
    return Response.json({ detail: "Adresse GN API unavailable." }, { status: 502 });
  }
}

import { NextRequest } from "next/server";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

type Context = { params: Promise<{ number: string }> };

// Avis d'un utilisateur connecté (créer/modifier = PUT, supprimer = DELETE), relayé à l'API Adresse GN.
async function relay(request: NextRequest, context: Context, method: "PUT" | "DELETE"): Promise<Response> {
  const { number } = await context.params;
  if (!/^[A-Za-z0-9-]{6,80}$/.test(number)) return Response.json({ detail: "Invalid address number." }, { status: 400 });
  const auth = request.headers.get("authorization");
  if (!auth || !/^Bearer\s+\S{10,4000}$/.test(auth)) return Response.json({ detail: "Connectez-vous pour continuer." }, { status: 401 });
  const base = (process.env.VIAGO_ADDRESS_API_BASE_URL ?? "https://adresse-gn-api.onrender.com").replace(/\/+$/, "");
  let payload: string | undefined;
  if (method === "PUT") {
    const raw = await request.text();
    if (raw.length > 4000) return Response.json({ detail: "Requête trop volumineuse." }, { status: 413 });
    payload = raw;
  }
  try {
    const upstream = await fetch(`${base}/api/v1/addresses/${encodeURIComponent(number)}/review/`, {
      method, headers: { Accept: "application/json", "Content-Type": "application/json", Authorization: auth },
      body: payload, cache: "no-store", signal: AbortSignal.timeout(15000),
    });
    const body = await upstream.text();
    return new Response(body.length > 100_000 ? "{}" : body, { status: upstream.status, headers: { "Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store" } });
  } catch {
    return Response.json({ detail: "Adresse GN API unavailable." }, { status: 502 });
  }
}

export const PUT = (r: NextRequest, c: Context) => relay(r, c, "PUT");
export const DELETE = (r: NextRequest, c: Context) => relay(r, c, "DELETE");

import { NextRequest } from "next/server";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

// Signalement d'un avis par un utilisateur connecté.
export async function POST(request: NextRequest, context: { params: Promise<{ id: string }> }): Promise<Response> {
  const { id } = await context.params;
  if (!/^[0-9a-fA-F-]{32,40}$/.test(id)) return Response.json({ detail: "Invalid review id." }, { status: 400 });
  const auth = request.headers.get("authorization");
  if (!auth || !/^Bearer\s+\S{10,4000}$/.test(auth)) return Response.json({ detail: "Connectez-vous pour continuer." }, { status: 401 });
  const base = (process.env.VIAGO_ADDRESS_API_BASE_URL ?? "https://adresse-gn-api.onrender.com").replace(/\/+$/, "");
  try {
    const upstream = await fetch(`${base}/api/v1/addresses/reviews/${encodeURIComponent(id)}/report/`, {
      method: "POST", headers: { Accept: "application/json", "Content-Type": "application/json", Authorization: auth },
      body: "{}", cache: "no-store", signal: AbortSignal.timeout(15000),
    });
    const body = await upstream.text();
    return new Response(body.length > 100_000 ? "{}" : body, { status: upstream.status, headers: { "Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store" } });
  } catch {
    return Response.json({ detail: "Adresse GN API unavailable." }, { status: 502 });
  }
}

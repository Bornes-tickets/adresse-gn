import { createReadStream } from "node:fs";
import { stat } from "node:fs/promises";
import { Readable } from "node:stream";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

// Fichier publie par infra/deploy/publish-apk.ps1 (jamais dans Git). Chemin fixe : aucune entree utilisateur.
const APK_PATH = "/var/lib/viago-downloads/viago.apk";

export async function GET(): Promise<Response> {
  let size = 0;
  try {
    const info = await stat(APK_PATH);
    if (!info.isFile() || info.size < 1_000_000 || info.size > 300_000_000) throw new Error("apk invalide");
    size = info.size;
  } catch {
    return new Response("L’application n’est pas encore disponible au téléchargement.", {
      status: 404,
      headers: { "Content-Type": "text/plain; charset=utf-8", "Cache-Control": "no-store" },
    });
  }
  const stream = Readable.toWeb(createReadStream(APK_PATH)) as unknown as ReadableStream;
  return new Response(stream, {
    headers: {
      "Content-Type": "application/vnd.android.package-archive",
      "Content-Length": String(size),
      "Content-Disposition": 'attachment; filename="viago.apk"',
      "Cache-Control": "no-store",
      "X-Content-Type-Options": "nosniff",
    },
  });
}

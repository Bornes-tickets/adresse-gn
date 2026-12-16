import { createHmac } from "node:crypto";

// Empreinte anonyme du client, uniquement pour limiter le debit par utilisateur cote routage.
// L'adresse IP elle-meme n'est jamais transmise ni conservee : seule une empreinte irreversible
// (HMAC avec le jeton du serveur) part vers le service local, qui s'en sert comme cle de compteur.
// Si aucune adresse fiable n'est disponible, tous les clients partagent le meme compteur (comportement precedent).
export function clientKey(request: Request, secret: string): string {
  const forwarded = request.headers.get("x-forwarded-for") ?? "";
  // Dernier element = celui ajoute par notre proxy ; les precedents peuvent etre falsifies par le client.
  const last = forwarded.split(",").map((v) => v.trim()).filter(Boolean).pop();
  const ip = last || request.headers.get("x-real-ip")?.trim() || "";
  if (!ip || ip.length > 64) return "";
  return createHmac("sha256", secret).update(`viago-client:${ip}`).digest("hex").slice(0, 24);
}

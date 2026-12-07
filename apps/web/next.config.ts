import type { NextConfig } from "next";

const securityHeaders = [
  {
    key: "X-Content-Type-Options",
    value: "nosniff",
  },
  {
    key: "X-Frame-Options",
    value: "DENY",
  },
  {
    key: "Referrer-Policy",
    value: "strict-origin-when-cross-origin",
  },
  {
    key: "Permissions-Policy",
    value: "camera=(), microphone=(), geolocation=(self)",
  },
];

const nextConfig: NextConfig = {
  poweredByHeader: false,

  /*
   * Local development may be opened with 127.0.0.1
   * while Next dev advertises localhost.
   *
   * Required for Next.js dev HMR resources.
   */
  allowedDevOrigins: [
    "127.0.0.1",
    "*.trycloudflare.com",
    "pc-dieila.tail2e1adc.ts.net",
  ],
  async rewrites() {
    const apiTarget = `${(process.env.VIAGO_API_PROXY_TARGET ?? "http://127.0.0.1:18000").replace(/\/+$/, "")}`;
    // Cible de l'API : VIAGO_API_PROXY_TARGET (VPS : http://127.0.0.1:18770), lue au build.
    // Si la cible est un autre site Next.js (Netlify -> site du VPS), VIAGO_API_PROXY_NO_SLASH=1
    // envoie l'adresse SANS "/" final : le site cible l'ajoute lui-meme avant l'API Django
    // (sinon il redirige vers la version sans "/" et la requete boucle).
    const apiRewrite = {
      source: "/api/:path*",
      destination: `${apiTarget}/api/:path*${process.env.VIAGO_API_PROXY_NO_SLASH === "1" ? "" : "/"}`,
    };
    // Netlify : les routes Viago (itineraire, lieux, fiche) vivent sur le site du VPS (graphe, base locale).
    // VIAGO_PROXY_VIAGO_API=1 les relaie vers VIAGO_API_PROXY_TARGET, avant les routes locales.
    // Active si VIAGO_PROXY_VIAGO_API=1, ou automatiquement quand la cible est un site distant
    // en HTTPS (Netlify -> VPS) : plus de reglage supplementaire a oublier. Sur le VPS la cible est
    // http://127.0.0.1:... donc les routes Viago restent locales.
    const remoteApiTarget = /^https:\/\//i.test(process.env.VIAGO_API_PROXY_TARGET ?? "");
    const viagoRewrites = (process.env.VIAGO_PROXY_VIAGO_API === "1" || remoteApiTarget)
      ? [{ source: "/viago-mobile/api/:path*", destination: `${apiTarget}/viago-mobile/api/:path*` }]
      : [];
    return {
      beforeFiles: viagoRewrites,
      afterFiles: [apiRewrite],
      fallback: [],
    };
  },

  async headers() {
    return [
      {
        source: "/(.*)",
        headers: securityHeaders,
      },
    ];
  },
};

export default nextConfig;

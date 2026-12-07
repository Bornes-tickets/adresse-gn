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
    return [
      {
        source: "/api/:path*",
        // Cible de l'API : VIAGO_API_PROXY_TARGET (VPS : http://127.0.0.1:18770), lue au build.
        // Si la cible est un autre site Next.js (Netlify -> site du VPS), VIAGO_API_PROXY_NO_SLASH=1
        // envoie l'adresse SANS "/" final : le site cible l'ajoute lui-meme avant l'API Django
        // (sinon il redirige vers la version sans "/" et la requete boucle).
        destination: `${(process.env.VIAGO_API_PROXY_TARGET ?? "http://127.0.0.1:18000").replace(/\/+$/, "")}/api/:path*${process.env.VIAGO_API_PROXY_NO_SLASH === "1" ? "" : "/"}`,
      },
    ];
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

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
        // Cible de l'API Django : variable VIAGO_API_PROXY_TARGET (VPS : http://127.0.0.1:18770),
        // lue au moment du build. Valeur par defaut : API locale de developpement.
        destination: `${(process.env.VIAGO_API_PROXY_TARGET ?? "http://127.0.0.1:18000").replace(/\/+$/, "")}/api/:path*/`,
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

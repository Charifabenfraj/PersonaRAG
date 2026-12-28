import type { NextConfig } from "next";

const BACKEND_API_URL =
  process.env.BACKEND_API_URL ?? "http://localhost:8000";

const nextConfig: NextConfig = {
  cacheComponents: true,
  partialPrefetching: true,
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  // Proxy all /api/* requests to the FastAPI backend. This keeps the
  // backend single source of truth and avoids exposing CORS or secrets
  // to the browser.
  async rewrites() {
    return [
      {
        source: "/api/:path*",
        destination: `${BACKEND_API_URL}/:path*`,
      },
    ];
  },
};

export default nextConfig;

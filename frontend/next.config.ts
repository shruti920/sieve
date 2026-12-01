import type { NextConfig } from "next";

// The Python API (backend/sieve/api.py). In production set SIEVE_API_URL to where it runs.
const API_URL = process.env.SIEVE_API_URL ?? "http://127.0.0.1:8000";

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
  // The browser only ever talks to this app; /api/* is forwarded to the Python API.
  // One origin means no CORS setup, and the API's address never reaches the browser.
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${API_URL}/api/:path*` }];
  },
};

export default nextConfig;

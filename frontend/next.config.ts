import type { NextConfig } from "next";

// Local builds talk to the local API. Only a Vercel build falls back to the hosted demo API.
const apiUrl =
  process.env.NEXT_PUBLIC_API_URL ||
  process.env.NEXT_PUBLIC_API_BASE_URL ||
  (process.env.VERCEL ? "https://repoguardian-rhd-api.vercel.app" : "http://127.0.0.1:8000");

// Addresses from earlier versions, so that bookmarks keep working.
const moved: Record<string, string> = {
  "/dashboard": "/",
  "/mission-control": "/",
  "/investigations": "/issues",
  "/incidents": "/issues",
  "/health": "/",
  "/weekly": "/brief",
  "/intelligence-map": "/architecture",
  "/code-intelligence": "/architecture",
  "/release-intelligence": "/releases",
  "/evaluation": "/settings",
  "/models": "/settings",
  "/mcp": "/settings",
  "/automation": "/review-queue",
  "/observatory": "/audit-log",
  "/system": "/settings"
};

const nextConfig: NextConfig = {
  agentRules: false,
  // `next dev` refuses its own scripts for any address it was not told about, and start-dev opens 127.0.0.1.
  allowedDevOrigins: ["127.0.0.1", "localhost"],
  env: { NEXT_PUBLIC_API_URL: apiUrl },
  redirects: async () => Object.entries(moved).map(([source, destination]) => ({ source, destination, permanent: false })),
  headers: async () => [
    {
      source: "/:path*",
      headers: [
        { key: "X-Content-Type-Options", value: "nosniff" },
        { key: "Referrer-Policy", value: "no-referrer" },
        { key: "Content-Security-Policy", value: "frame-ancestors 'none'; object-src 'none'; base-uri 'self'" }
      ]
    }
  ]
};

export default nextConfig;

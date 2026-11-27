import type { NextConfig } from "next";

// Where Django runs. Locally that is the dev server on port 8000;
// on Vercel it is set to the Render address (render.yaml, D-23).
const BACKEND_URL = process.env.BACKEND_URL ?? "http://127.0.0.1:8000";

const nextConfig: NextConfig = {
  // Django URLs end with a slash ("/api/health/"). Stop Next.js from
  // redirecting those away, so they reach Django unchanged.
  skipTrailingSlashRedirect: true,

  // The browser only talks to this Next.js domain. Anything under /api is
  // forwarded to Django, so the session cookie and CSRF cookie belong to
  // one domain and no CORS setup is needed (D-17).
  async rewrites() {
    return [
      { source: "/api/:path*/", destination: `${BACKEND_URL}/api/:path*/` },
      { source: "/api/:path*", destination: `${BACKEND_URL}/api/:path*` },
    ];
  },
};

export default nextConfig;

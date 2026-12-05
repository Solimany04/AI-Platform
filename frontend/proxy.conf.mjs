// The browser only talks to the Angular dev server (port 3000). Anything
// under /api is forwarded to Django, so the session cookie and the CSRF
// cookie belong to one domain and no CORS setup is needed (D-17, D-36).
// In production, vercel.json does the same forwarding.
//
// Set BACKEND_URL if Django is not on http://127.0.0.1:8000.
const target = process.env.BACKEND_URL ?? 'http://127.0.0.1:8000';

// The key ends in a slash on purpose: '/api' alone would also catch the
// /api-keys page and send it to Django.
export default {
  '/api/': {
    target,
    secure: false,
    changeOrigin: true,
  },
};

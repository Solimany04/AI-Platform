# Frontend

Next.js website (D-17). It calls the Django API through `/api`, which
`next.config.ts` forwards to the backend.

```bash
npm install
npm run dev        # http://localhost:3000
```

Set `BACKEND_URL` if Django is not on `http://127.0.0.1:8000`.

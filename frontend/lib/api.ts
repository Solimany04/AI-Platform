// Small wrapper around fetch for talking to Django through /api.
//
// Django protects every POST with a CSRF token. It hands the token out as
// a `csrftoken` cookie (GET /api/auth/csrf/), and expects it back in the
// X-CSRFToken header. The session cookie itself is HttpOnly, so this code
// never sees it: the browser attaches it automatically.

export type User = {
  id: number;
  email: string;
  username: string;
  date_joined: string;
};

// Django REST framework error bodies look like
// {"email": ["..."], "non_field_errors": ["..."]}.
export type FieldErrors = Record<string, string[] | string>;

export class ApiError extends Error {
  constructor(
    public status: number,
    public fields: FieldErrors = {},
  ) {
    super(`API request failed with status ${status}`);
  }
}

function readCookie(name: string): string | undefined {
  return document.cookie
    .split("; ")
    .find((row) => row.startsWith(`${name}=`))
    ?.split("=")[1];
}

async function ensureCsrfToken(): Promise<string> {
  let token = readCookie("csrftoken");
  if (!token) {
    await fetch("/api/auth/csrf/", { credentials: "same-origin" });
    token = readCookie("csrftoken");
  }
  return token ?? "";
}

export async function api<T>(path: string, options: { method?: string; body?: unknown } = {}): Promise<T> {
  const method = options.method ?? "GET";
  const headers: Record<string, string> = {};

  if (method !== "GET") {
    headers["X-CSRFToken"] = await ensureCsrfToken();
  }
  if (options.body !== undefined) {
    headers["Content-Type"] = "application/json";
  }

  const res = await fetch(`/api${path}`, {
    method,
    headers,
    credentials: "same-origin",
    body: options.body === undefined ? undefined : JSON.stringify(options.body),
  });

  if (!res.ok) {
    const fields = res.headers.get("content-type")?.includes("json") ? await res.json() : {};
    throw new ApiError(res.status, fields);
  }
  return (res.status === 204 ? undefined : await res.json()) as T;
}

export const auth = {
  me: () => api<User>("/auth/me/"),
  signup: (email: string, password: string) =>
    api<User>("/auth/signup/", { method: "POST", body: { email, password } }),
  login: (email: string, password: string) =>
    api<User>("/auth/login/", { method: "POST", body: { email, password } }),
  logout: () => api<void>("/auth/logout/", { method: "POST" }),
};

export type Worker = {
  id: string;
  name: string;
  os: "windows" | "macos" | "linux";
  app_version: string;
  status: "online" | "offline" | "revoked";
  last_seen_at: string | null;
  created_at: string;
  models: LocalModel[];
};

export type LocalModel = { name: string; runtime: string; is_available: boolean };

export type PairingCode = { code: string; expires_at: string };

export const workers = {
  list: () => api<Worker[]>("/workers/"),
  newCode: () => api<PairingCode>("/workers/pairing-codes/", { method: "POST" }),
  revoke: (id: string) => api<Worker>(`/workers/${id}/revoke/`, { method: "POST" }),
};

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
  is_demo: boolean;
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
  const isForm = options.body instanceof FormData;

  if (method !== "GET") {
    headers["X-CSRFToken"] = await ensureCsrfToken();
  }
  // FormData (file uploads) sets its own multipart Content-Type.
  if (options.body !== undefined && !isForm) {
    headers["Content-Type"] = "application/json";
  }

  const res = await fetch(`/api${path}`, {
    method,
    headers,
    credentials: "same-origin",
    body: options.body === undefined ? undefined : isForm ? (options.body as FormData) : JSON.stringify(options.body),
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

// server is the address to pair with when it is not localhost (the live site).
export type PairingCode = { code: string; expires_at: string; server: string | null };

export const workers = {
  list: () => api<Worker[]>("/workers/"),
  newCode: () => api<PairingCode>("/workers/pairing-codes/", { method: "POST" }),
  revoke: (id: string) => api<Worker>(`/workers/${id}/revoke/`, { method: "POST" }),
};

export type Script = {
  id: string;
  task_type: string;
  version: number;
  sha256: string;
  notes: string;
  is_active: boolean;
  created_at: string;
  code?: string;
};

export const scripts = {
  list: () => api<Script[]>("/scripts/"),
  get: (id: string) => api<Script>(`/scripts/${id}/`),
  upload: (file: File, notes: string) => {
    const form = new FormData();
    form.append("task_type", "quiz");
    form.append("file", file);
    form.append("notes", notes);
    return api<Script>("/scripts/", { method: "POST", body: form });
  },
  activate: (id: string) => api<Script>(`/scripts/${id}/activate/`, { method: "POST" }),
};

export type JobStatus = "queued" | "running" | "succeeded" | "failed" | "cancelled";

export type Job = {
  id: string;
  task_type: string;
  status: JobStatus;
  source: "web" | "api" | "telegram";
  reply_chat_title: string | null;
  script_version: number | null;
  worker_name: string | null;
  question_count: number | null;
  error_message: string;
  queued_at: string;
  started_at: string | null;
  finished_at: string | null;
};

export type JobEvent = {
  level: "info" | "warning" | "error";
  message: string;
  progress_pct: number | null;
  created_at: string;
};

export type Poll = {
  question: string;
  options: string[];
  correct_option_id: number;
  explanation?: string;
};

export type Delivery = {
  id: string;
  label: string;
  chat_title: string;
  status: "pending" | "sending" | "sent" | "failed";
  attempts: number;
  sent_count: number;
  last_error: string;
  sent_at: string | null;
};

export type JobDetail = Job & {
  events: JobEvent[];
  attachments: { kind: string; original_name: string; size_bytes: number }[];
  polls: Poll[] | null; // set when the job succeeded
  deliveries: Delivery[];
};

export const jobs = {
  list: () => api<Job[]>("/jobs/"),
  get: (id: string) => api<JobDetail>(`/jobs/${id}/`),
  // Questions come either as pasted text or as a .txt file.
  submitQuiz: (input: { text: string } | { file: File }, destinationIds: string[] = []) => {
    const form = new FormData();
    form.append("task_type", "quiz");
    if ("file" in input) form.append("file", input.file);
    else form.append("text", input.text);
    destinationIds.forEach((id) => form.append("destinations", id));
    return api<JobDetail>("/jobs/", { method: "POST", body: form });
  },
  cancel: (id: string) => api<JobDetail>(`/jobs/${id}/cancel/`, { method: "POST" }),
};

export type Destination = {
  id: string;
  kind: "telegram" | "webhook";
  label: string;
  bot_username: string;
  chat_title: string;
  chat_type: string;
  is_active: boolean;
  created_at: string;
};

export type TelegramChat = { id: number; type: string; title: string };

export const destinations = {
  list: () => api<Destination[]>("/destinations/"),
  addTelegram: (token: string, label: string) =>
    api<Destination>("/destinations/telegram/", { method: "POST", body: { token, label } }),
  chats: (id: string) => api<TelegramChat[]>(`/destinations/${id}/chats/`),
  chooseChat: (id: string, chatId: number) =>
    api<Destination>(`/destinations/${id}/chat/`, { method: "POST", body: { chat_id: chatId } }),
  remove: (id: string) => api<void>(`/destinations/${id}/`, { method: "DELETE" }),
  retryDelivery: (id: string) => api<Delivery>(`/deliveries/${id}/retry/`, { method: "POST" }),
};

// Turns a DRF error body into one readable line for the page.
export type ApiKey = {
  id: string;
  name: string;
  prefix: string;
  created_at: string;
  last_used_at: string | null;
  revoked_at: string | null;
  key?: string; // only in the answer to create, shown once
};

// Keys for the public API at /api/v1/ (D-29). Managed with the session
// cookie only, so a leaked key cannot make more keys.
export const apiKeys = {
  list: () => api<ApiKey[]>("/api-keys/"),
  create: (name: string) => api<ApiKey>("/api-keys/", { method: "POST", body: { name } }),
  revoke: (id: string) => api<ApiKey>(`/api-keys/${id}/revoke/`, { method: "POST" }),
};

export function errorText(err: unknown): string {
  if (!(err instanceof ApiError)) return "Something went wrong. Is the server running?";
  const messages = Object.values(err.fields).flat();
  return messages.length ? messages.join(" ") : `Request failed (${err.status}).`;
}

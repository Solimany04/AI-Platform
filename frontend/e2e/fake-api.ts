import { test as base, expect, Page, Request, Route } from '@playwright/test';

// A small stand-in for the Django REST API, run inside the browser through
// Playwright's request routing. It keeps its data in memory for one test,
// checks the CSRF header like Django does, and answers with the same JSON
// shapes, so the tests exercise the real Angular code end to end.

export interface FakeUser {
  id: number;
  email: string;
  username: string;
  date_joined: string;
  is_demo: boolean;
}

export interface FakeWorker {
  id: string;
  name: string;
  os: 'windows' | 'macos' | 'linux';
  app_version: string;
  status: 'online' | 'offline' | 'revoked';
  last_seen_at: string | null;
  created_at: string;
  models: { name: string; runtime: string; is_available: boolean }[];
}

export interface FakeDestination {
  id: string;
  kind: 'telegram';
  label: string;
  bot_username: string;
  chat_title: string;
  chat_type: string;
  is_active: boolean;
  created_at: string;
}

export interface FakeDelivery {
  id: string;
  label: string;
  chat_title: string;
  status: 'pending' | 'sending' | 'sent' | 'failed';
  attempts: number;
  sent_count: number;
  last_error: string;
  sent_at: string | null;
}

export interface FakePoll {
  question: string;
  options: string[];
  correct_option_id: number;
  explanation?: string;
}

export interface FakeJob {
  id: string;
  task_type: 'quiz';
  status: 'queued' | 'running' | 'succeeded' | 'failed' | 'cancelled';
  source: 'web' | 'api' | 'telegram';
  reply_chat_title: string | null;
  script_version: number | null;
  worker_name: string | null;
  question_count: number | null;
  error_message: string;
  queued_at: string;
  started_at: string | null;
  finished_at: string | null;
  events: {
    level: 'info' | 'warning' | 'error';
    message: string;
    progress_pct: number | null;
    created_at: string;
  }[];
  attachments: { kind: string; original_name: string; size_bytes: number }[];
  polls: FakePoll[] | null;
  deliveries: FakeDelivery[];
}

export interface FakeScript {
  id: string;
  task_type: 'quiz';
  version: number;
  sha256: string;
  notes: string;
  is_active: boolean;
  created_at: string;
  code: string;
}

export interface FakeApiKey {
  id: string;
  name: string;
  prefix: string;
  created_at: string;
  last_used_at: string | null;
  revoked_at: string | null;
}

type Json = unknown;
interface Answer {
  status?: number;
  body?: Json;
}
type Handler = (req: Request, match: RegExpMatchArray) => Answer | Promise<Answer>;

export const CSRF_TOKEN = 'e2e-csrf-token';
export const PASSWORD = 'correct-horse';
export const DEMO = { email: 'demo@example.com', password: 'try-the-demo' };

export class FakeApi {
  /** Accounts that can log in, by email. */
  readonly accounts = new Map<string, FakeUser>();
  /** Who the session cookie belongs to, or null when logged out. */
  session: FakeUser | null = null;
  /** Set to false to act as if Django is not running. */
  up = true;
  /** Every request that changed something, for assertions. */
  readonly writes: { method: string; path: string; body: Json }[] = [];

  readonly workers: FakeWorker[] = [];
  /** Pairing codes handed out, newest last. */
  readonly pairingCodes: string[] = [];
  readonly destinations: FakeDestination[] = [];
  /** Newest first, like the API. */
  readonly jobs: FakeJob[] = [];
  /** Newest first, like the API. */
  readonly scripts: FakeScript[] = [];
  readonly apiKeys: FakeApiKey[] = [];
  /** Chats each bot has seen, by destination id (what getUpdates would return). */
  readonly botChats = new Map<string, { id: number; type: string; title: string }[]>();

  /** The active quiz script version, or null before one is uploaded. */
  get activeScriptVersion(): number | null {
    return this.scripts.find((s) => s.is_active)?.version ?? null;
  }

  private readonly handlers: { method: string; path: RegExp; handle: Handler }[] = [];
  private nextId = 100;

  constructor(private readonly page: Page) {
    this.addAccount('sara@example.com');
    this.addAccount(DEMO.email, true);
    this.addScript('def run(text, llm):\n    return []\n', 'sample');

    this.on('GET', /^\/api\/health\/$/, () => ({ body: { status: 'ok' } }));
    this.on('GET', /^\/api\/auth\/csrf\/$/, async () => {
      await this.page
        .context()
        .addCookies([
          { name: 'csrftoken', value: CSRF_TOKEN, url: this.page.url() || 'http://localhost' },
        ]);
      return { body: { detail: 'CSRF cookie set' } };
    });
    this.on('GET', /^\/api\/auth\/me\/$/, () =>
      this.session ? { body: this.session } : this.notLoggedIn(),
    );
    this.on('POST', /^\/api\/auth\/login\/$/, (req) => {
      const { email, password } = req.postDataJSON() as { email: string; password: string };
      const user = this.accounts.get(email);
      const expected = user?.is_demo ? DEMO.password : PASSWORD;
      if (!user || password !== expected) {
        return { status: 400, body: { non_field_errors: ['Wrong email or password.'] } };
      }
      this.session = user;
      return { body: user };
    });
    this.on('POST', /^\/api\/auth\/signup\/$/, (req) => {
      const { email, password } = req.postDataJSON() as { email: string; password: string };
      if (!email.includes('@')) {
        return { status: 400, body: { email: ['Enter a valid email address.'] } };
      }
      if (this.accounts.has(email)) {
        return { status: 400, body: { email: ['A user with that email already exists.'] } };
      }
      if (password.length < 8) {
        return { status: 400, body: { password: ['This password is too short.'] } };
      }
      this.session = this.addAccount(email);
      return { status: 201, body: this.session };
    });
    this.on('POST', /^\/api\/auth\/logout\/$/, () => {
      this.session = null;
      return { status: 204 };
    });

    // Workers (dashboard)
    this.on('GET', /^\/api\/workers\/$/, () => this.authed(() => ({ body: this.workers })));
    this.on('POST', /^\/api\/workers\/pairing-codes\/$/, () =>
      this.authed(() => {
        const code = `CODE-${String(this.pairingCodes.length + 1).padStart(4, '0')}`;
        this.pairingCodes.push(code);
        return { status: 201, body: { code, expires_at: '2026-12-05T12:10:00Z', server: null } };
      }),
    );
    this.on('POST', /^\/api\/workers\/([^/]+)\/revoke\/$/, (_req, m) =>
      this.authed(() => {
        const worker = this.workers.find((w) => w.id === m[1]);
        if (!worker) return { status: 404, body: { detail: 'Not found.' } };
        worker.status = 'revoked';
        return { body: worker };
      }),
    );

    // Scripts
    this.on('GET', /^\/api\/scripts\/$/, () =>
      this.authed(() => ({ body: this.scripts.map(withoutCode) })),
    );
    this.on('GET', /^\/api\/scripts\/([^/]+)\/$/, (_req, m) =>
      this.authed(() => {
        const script = this.scripts.find((s) => s.id === m[1]);
        return script ? { body: script } : { status: 404, body: { detail: 'Not found.' } };
      }),
    );
    this.on('POST', /^\/api\/scripts\/$/, (req) =>
      this.writable(() => {
        const form = parseMultipart(req);
        const code = form.files['file'] ?? '';
        if (!form.fileNames['file']?.endsWith('.py')) {
          return { status: 400, body: { file: ['Upload a .py file.'] } };
        }
        if (!code.includes('def run(')) {
          return { status: 400, body: { file: ['The script needs a run(text, llm) function.'] } };
        }
        return { status: 201, body: this.addScript(code, form.fields['notes']?.[0] ?? '') };
      }),
    );
    this.on('POST', /^\/api\/scripts\/([^/]+)\/activate\/$/, (_req, m) =>
      this.writable(() => {
        const script = this.scripts.find((s) => s.id === m[1]);
        if (!script) return { status: 404, body: { detail: 'Not found.' } };
        for (const s of this.scripts) s.is_active = s === script;
        return { body: script };
      }),
    );

    // Destinations
    this.on('GET', /^\/api\/destinations\/$/, () =>
      this.authed(() => ({ body: this.destinations })),
    );
    this.on('POST', /^\/api\/destinations\/telegram\/$/, (req) =>
      this.writable(() => {
        const { token, label } = req.postDataJSON() as { token: string; label: string };
        if (!/^\d+:[\w-]+$/.test(token)) {
          return { status: 400, body: { token: ['Telegram did not accept this token.'] } };
        }
        return { status: 201, body: this.addDestination(label || 'Telegram bot', false) };
      }),
    );
    this.on('GET', /^\/api\/destinations\/([^/]+)\/chats\/$/, (_req, m) =>
      this.authed(() => ({ body: this.botChats.get(m[1]) ?? [] })),
    );
    this.on('POST', /^\/api\/destinations\/([^/]+)\/chat\/$/, (req, m) =>
      this.writable(() => {
        const destination = this.destinations.find((d) => d.id === m[1]);
        const { chat_id } = req.postDataJSON() as { chat_id: number };
        const chat = this.botChats.get(m[1])?.find((c) => c.id === chat_id);
        if (!destination || !chat) return { status: 404, body: { detail: 'Not found.' } };
        Object.assign(destination, {
          is_active: true,
          chat_title: chat.title,
          chat_type: chat.type,
        });
        return { body: destination };
      }),
    );
    this.on('DELETE', /^\/api\/destinations\/([^/]+)\/$/, (_req, m) =>
      this.writable(() => {
        const at = this.destinations.findIndex((d) => d.id === m[1]);
        if (at < 0) return { status: 404, body: { detail: 'Not found.' } };
        this.destinations.splice(at, 1);
        return { status: 204 };
      }),
    );

    // API keys (D-29)
    this.on('GET', /^\/api\/api-keys\/$/, () => this.authed(() => ({ body: this.apiKeys })));
    this.on('POST', /^\/api\/api-keys\/$/, (req) =>
      this.writable(() => {
        const { name } = req.postDataJSON() as { name: string };
        const secret = `aip_${this.newId().replace('-', '')}SECRETPART`;
        const key: FakeApiKey = {
          id: this.newId(),
          name,
          prefix: secret.slice(0, 12),
          created_at: '2026-12-05T12:00:00Z',
          last_used_at: null,
          revoked_at: null,
        };
        this.apiKeys.unshift(key);
        return { status: 201, body: { ...key, key: secret } };
      }),
    );
    this.on('POST', /^\/api\/api-keys\/([^/]+)\/revoke\/$/, (_req, m) =>
      this.writable(() => {
        const key = this.apiKeys.find((k) => k.id === m[1]);
        if (!key) return { status: 404, body: { detail: 'Not found.' } };
        key.revoked_at = '2026-12-05T12:01:00Z';
        return { body: key };
      }),
    );

    // Jobs
    this.on('GET', /^\/api\/jobs\/$/, () => this.authed(() => ({ body: this.jobs.map(summary) })));
    this.on('GET', /^\/api\/jobs\/([^/]+)\/$/, (_req, m) =>
      this.authed(() => {
        const job = this.jobs.find((j) => j.id === m[1]);
        return job ? { body: job } : { status: 404, body: { detail: 'Not found.' } };
      }),
    );
    this.on('POST', /^\/api\/jobs\/$/, (req) =>
      this.writable(() => {
        const form = parseMultipart(req);
        if (this.activeScriptVersion === null) {
          return { status: 400, body: { non_field_errors: ['Upload a quiz script first.'] } };
        }
        const text = form.files['file'] ?? form.fields['text']?.[0] ?? '';
        const count = text.split(/\n\s*\n/).filter((block) => block.trim()).length;
        if (!count) return { status: 400, body: { text: ['No questions found.'] } };
        const chosen = form.fields['destinations'] ?? [];
        const job = this.addJob({
          question_count: count,
          attachments: [
            {
              kind: 'questions',
              original_name: form.fileNames['file'] ?? 'pasted.txt',
              size_bytes: text.length,
            },
          ],
          deliveries: this.destinations
            .filter((d) => chosen.includes(d.id))
            .map((d) => ({
              id: this.newId(),
              label: d.label,
              chat_title: d.chat_title,
              status: 'pending' as const,
              attempts: 0,
              sent_count: 0,
              last_error: '',
              sent_at: null,
            })),
        });
        return { status: 201, body: job };
      }),
    );
    this.on('POST', /^\/api\/jobs\/([^/]+)\/cancel\/$/, (_req, m) =>
      this.writable(() => {
        const job = this.jobs.find((j) => j.id === m[1]);
        if (!job) return { status: 404, body: { detail: 'Not found.' } };
        job.status = 'cancelled';
        job.finished_at = '2026-12-05T12:00:03Z';
        job.events.push({
          level: 'warning',
          message: 'Cancelled.',
          progress_pct: null,
          created_at: '2026-12-05T12:00:03Z',
        });
        return { body: job };
      }),
    );
    this.on('POST', /^\/api\/deliveries\/([^/]+)\/retry\/$/, (_req, m) =>
      this.writable(() => {
        const delivery = this.jobs.flatMap((j) => j.deliveries).find((d) => d.id === m[1]);
        if (!delivery) return { status: 404, body: { detail: 'Not found.' } };
        delivery.status = 'pending';
        delivery.last_error = '';
        return { body: delivery };
      }),
    );
  }

  /** Adds a script version and makes it the active one. */
  addScript(code: string, notes = ''): FakeScript {
    for (const s of this.scripts) s.is_active = false;
    const script: FakeScript = {
      id: this.newId(),
      task_type: 'quiz',
      version: this.scripts.length + 1,
      sha256: 'f'.repeat(64),
      notes,
      is_active: true,
      created_at: '2026-12-05T12:00:00Z',
      code,
    };
    this.scripts.unshift(script);
    return script;
  }

  /** A Telegram bot with a chosen chat (or not yet, with active=false). */
  addDestination(label = 'My Quiz Bot', active = true): FakeDestination {
    const destination: FakeDestination = {
      id: this.newId(),
      kind: 'telegram',
      label,
      bot_username: label.toLowerCase().replace(/\W+/g, '_') + '_bot',
      chat_title: active ? 'Week 1 study group' : '',
      chat_type: active ? 'group' : '',
      is_active: active,
      created_at: '2026-12-05T12:00:00Z',
    };
    this.destinations.push(destination);
    return destination;
  }

  /** Adds a job as if it had been submitted earlier. */
  addJob(fields: Partial<FakeJob> = {}): FakeJob {
    const job: FakeJob = {
      id: this.newId(),
      task_type: 'quiz',
      status: 'queued',
      source: 'web',
      reply_chat_title: null,
      script_version: this.activeScriptVersion,
      worker_name: null,
      question_count: 2,
      error_message: '',
      queued_at: '2026-12-05T12:00:00Z',
      started_at: null,
      finished_at: null,
      events: [
        {
          level: 'info',
          message: 'Queued with 2 questions. Waiting for your PC worker.',
          progress_pct: null,
          created_at: '2026-12-05T12:00:00Z',
        },
      ],
      attachments: [{ kind: 'questions', original_name: 'pasted.txt', size_bytes: 80 }],
      polls: null,
      deliveries: [],
      ...fields,
    };
    this.jobs.unshift(job);
    return job;
  }

  /** The PC picks the job up and reports a percentage. */
  runJob(job: FakeJob, pct = 50): void {
    job.status = 'running';
    job.worker_name = 'Test laptop';
    job.started_at = '2026-12-05T12:00:01Z';
    job.events.push({
      level: 'info',
      message: `Question 2 of ${job.question_count}`,
      progress_pct: pct,
      created_at: '2026-12-05T12:00:02Z',
    });
  }

  /** The PC finishes: polls are ready and every delivery is sent. */
  finishJob(job: FakeJob, polls: FakePoll[] = SAMPLE_POLLS): void {
    job.status = 'succeeded';
    job.worker_name ??= 'Test laptop';
    job.finished_at = '2026-12-05T12:00:05Z';
    job.polls = polls;
    job.events.push({
      level: 'info',
      message: `Done: ${polls.length} polls ready.`,
      progress_pct: 100,
      created_at: '2026-12-05T12:00:05Z',
    });
    for (const d of job.deliveries) {
      d.status = 'sent';
      d.sent_count = polls.length;
    }
  }

  /** A PC finishing `aiplatform-worker pair`. */
  pairWorker(name = 'Test laptop'): FakeWorker {
    const worker: FakeWorker = {
      id: this.newId(),
      name,
      os: 'windows',
      app_version: '0.3.0',
      status: 'online',
      last_seen_at: '2026-12-05T12:00:00Z',
      created_at: '2026-12-05T12:00:00Z',
      models: [{ name: 'Qwen2.5 3B Instruct', runtime: 'llama.cpp', is_available: true }],
    };
    this.workers.push(worker);
    return worker;
  }

  /** Answers only for a logged-in session, like Django's IsAuthenticated. */
  authed(answer: () => Answer): Answer {
    return this.session ? answer() : this.notLoggedIn();
  }

  /** The demo account may look but not change anything (D-24). */
  writable(answer: () => Answer): Answer {
    if (!this.session) return this.notLoggedIn();
    if (this.session.is_demo) {
      return { status: 403, body: { detail: 'The demo account is read-only.' } };
    }
    return answer();
  }

  addAccount(email: string, isDemo = false): FakeUser {
    const user: FakeUser = {
      id: this.accounts.size + 1,
      email,
      username: email.split('@')[0],
      date_joined: '2026-11-27T10:00:00Z',
      is_demo: isDemo,
    };
    this.accounts.set(email, user);
    return user;
  }

  /** Starts the test already logged in. */
  loginAs(email = 'sara@example.com'): FakeUser {
    this.session = this.accounts.get(email)!;
    return this.session;
  }

  /** Adds or replaces an endpoint. Later handlers win over earlier ones. */
  on(method: string, path: RegExp, handle: Handler): void {
    this.handlers.unshift({ method, path, handle });
  }

  newId(): string {
    return `id-${this.nextId++}`;
  }

  notLoggedIn(): Answer {
    return { status: 403, body: { detail: 'Authentication credentials were not provided.' } };
  }

  async install(): Promise<void> {
    await this.page.route('**/api/**', (route) => this.handle(route));
  }

  private async handle(route: Route): Promise<void> {
    const req = route.request();
    const path = new URL(req.url()).pathname;
    if (!this.up) return route.abort('connectionrefused');

    if (!['GET', 'HEAD', 'OPTIONS'].includes(req.method())) {
      // Django rejects a write without the cookie value in X-CSRFToken.
      if ((await req.headerValue('x-csrftoken')) !== CSRF_TOKEN) {
        return this.reply(route, {
          status: 403,
          body: { detail: 'CSRF Failed: CSRF token missing.' },
        });
      }
      const isForm = (req.headers()['content-type'] ?? '').startsWith('multipart/');
      this.writes.push({
        method: req.method(),
        path,
        body: isForm ? parseMultipart(req) : safeJson(req),
      });
    }

    for (const h of this.handlers) {
      const match = path.match(h.path);
      if (match && h.method === req.method()) {
        return this.reply(route, await h.handle(req, match));
      }
    }
    return this.reply(route, { status: 404, body: { detail: 'Not found.' } });
  }

  private reply(route: Route, answer: Answer): Promise<void> {
    const status = answer.status ?? 200;
    if (status === 204 || answer.body === undefined) return route.fulfill({ status });
    return route.fulfill({ status, json: answer.body });
  }
}

export const SAMPLE_POLLS: FakePoll[] = [
  {
    question: 'What is the capital of Egypt?',
    options: ['Alexandria', 'Cairo', 'Giza'],
    correct_option_id: 1,
  },
  {
    question: 'Which planet is known as the Red Planet?',
    options: ['Venus', 'Mars', 'Jupiter'],
    correct_option_id: 1,
    explanation: 'Iron oxide on its surface makes it look red.',
  },
];

/** The script list leaves out the code; GET /api/scripts/<id>/ has it. */
function withoutCode(script: FakeScript): Partial<FakeScript> {
  const copy: Partial<FakeScript> = { ...script };
  delete copy.code;
  return copy;
}

/** The list endpoint leaves out the heavy fields. */
function summary(job: FakeJob): Partial<FakeJob> {
  const copy: Partial<FakeJob> = { ...job };
  delete copy.events;
  delete copy.attachments;
  delete copy.polls;
  delete copy.deliveries;
  return copy;
}

interface Multipart {
  fields: Record<string, string[]>;
  files: Record<string, string>;
  fileNames: Record<string, string>;
}

/** Reads a multipart/form-data body (the browser's FormData) into fields and files. */
export function parseMultipart(req: Request): Multipart {
  const result: Multipart = { fields: {}, files: {}, fileNames: {} };
  const type = req.headers()['content-type'] ?? '';
  const boundary = type.split('boundary=')[1];
  const raw = req.postDataBuffer()?.toString('utf8') ?? '';
  if (!boundary) return result;
  for (const part of raw.split(`--${boundary}`)) {
    const [head, ...bodyParts] = part.split('\r\n\r\n');
    const name = head.match(/name="([^"]+)"/)?.[1];
    if (!name) continue;
    const body = bodyParts.join('\r\n\r\n').replace(/\r\n$/, '');
    const fileName = head.match(/filename="([^"]*)"/)?.[1];
    if (fileName !== undefined) {
      result.files[name] = body;
      result.fileNames[name] = fileName;
    } else {
      (result.fields[name] ??= []).push(body);
    }
  }
  return result;
}

function safeJson(req: Request): Json {
  try {
    return req.postDataJSON();
  } catch {
    return req.postData();
  }
}

/** `test` with a fresh fake API for each test, already listening. */
export const test = base.extend<{ api: FakeApi }>({
  api: [
    async ({ page }, use) => {
      const api = new FakeApi(page);
      await api.install();
      await use(api);
    },
    // Installed in every test, so no request can slip through to a real server.
    { auto: true },
  ],
});

export { expect };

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

  private readonly handlers: { method: string; path: RegExp; handle: Handler }[] = [];
  private nextId = 100;

  constructor(private readonly page: Page) {
    this.addAccount('sara@example.com');
    this.addAccount(DEMO.email, true);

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
      this.writes.push({ method: req.method(), path, body: safeJson(req) });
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

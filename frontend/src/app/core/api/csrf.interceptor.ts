import { HttpClient, HttpInterceptorFn } from '@angular/common/http';
import { inject } from '@angular/core';
import { map, switchMap } from 'rxjs';

export const CSRF_COOKIE = 'csrftoken';
export const CSRF_HEADER = 'X-CSRFToken';
export const CSRF_URL = '/api/auth/csrf/';

const SAFE_METHODS = new Set(['GET', 'HEAD', 'OPTIONS']);

export function readCookie(name: string): string | undefined {
  return document.cookie
    .split('; ')
    .find((row) => row.startsWith(`${name}=`))
    ?.split('=')[1];
}

/**
 * Django protects every POST with a CSRF token. It hands the token out as a
 * `csrftoken` cookie (GET /api/auth/csrf/) and expects it back in the
 * X-CSRFToken header. This interceptor adds that header to every /api
 * request that changes something, and fetches the cookie first when it is
 * missing.
 *
 * The session cookie itself is HttpOnly, so this code never sees it: the
 * browser attaches it, because the app and /api share one domain (D-17).
 */
export const csrfInterceptor: HttpInterceptorFn = (req, next) => {
  if (SAFE_METHODS.has(req.method) || !req.url.startsWith('/api/')) {
    return next(req);
  }

  const send = (token: string | undefined) =>
    next(req.clone({ setHeaders: { [CSRF_HEADER]: token ?? '' } }));

  const token = readCookie(CSRF_COOKIE);
  if (token) return send(token);

  // The cookie request is a GET, so it passes straight through above.
  return inject(HttpClient)
    .get(CSRF_URL)
    .pipe(
      map(() => readCookie(CSRF_COOKIE)),
      switchMap(send),
    );
};

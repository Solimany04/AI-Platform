import { HttpErrorResponse } from '@angular/common/http';

// Django REST framework error bodies look like
// {"email": ["..."], "non_field_errors": ["..."]}.
export type FieldErrors = Record<string, string[] | string>;

/**
 * The field errors inside a failed API answer, or an empty object when the
 * answer had none (a network error, or an HTML error page from a proxy).
 */
export function fieldErrors(err: unknown): FieldErrors {
  if (!(err instanceof HttpErrorResponse) || err.status === 0) return {};
  const body: unknown = err.error;
  if (body === null || typeof body !== 'object' || Array.isArray(body)) return {};
  return body as FieldErrors;
}

/** Turns a failed API call into one readable line for the page. */
export function errorText(err: unknown): string {
  if (!(err instanceof HttpErrorResponse) || err.status === 0) {
    return 'Something went wrong. Is the server running?';
  }
  const messages = Object.values(fieldErrors(err)).flat();
  return messages.length ? messages.join(' ') : `Request failed (${err.status}).`;
}

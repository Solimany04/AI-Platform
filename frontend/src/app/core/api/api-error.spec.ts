import { HttpErrorResponse } from '@angular/common/http';

import { errorText, fieldErrors } from './api-error';

describe('api errors', () => {
  const response = (status: number, error: unknown) => new HttpErrorResponse({ status, error });

  it('reads DRF field errors from a failed answer', () => {
    const err = response(400, { email: ['Enter a valid email.'] });
    expect(fieldErrors(err)).toEqual({ email: ['Enter a valid email.'] });
  });

  it('has no field errors for a network failure or a non-JSON body', () => {
    expect(fieldErrors(response(0, null))).toEqual({});
    expect(fieldErrors(response(502, '<html>Bad gateway</html>'))).toEqual({});
    expect(fieldErrors(new Error('boom'))).toEqual({});
  });

  it('joins every message into one line', () => {
    const err = response(400, { file: ['Too big.'], non_field_errors: 'Try again.' });
    expect(errorText(err)).toBe('Too big. Try again.');
  });

  it('falls back to the status code, or to a server hint', () => {
    expect(errorText(response(500, null))).toBe('Request failed (500).');
    expect(errorText(response(0, null))).toBe('Something went wrong. Is the server running?');
    expect(errorText('not an http error')).toBe('Something went wrong. Is the server running?');
  });
});

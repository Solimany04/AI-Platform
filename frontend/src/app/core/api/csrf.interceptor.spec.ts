import { HttpClient, provideHttpClient, withInterceptors } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';

import { CSRF_HEADER, CSRF_URL, csrfInterceptor } from './csrf.interceptor';

describe('csrfInterceptor', () => {
  let http: HttpClient;
  let backend: HttpTestingController;

  const setCookie = (value: string) => (document.cookie = `csrftoken=${value}; path=/`);
  const clearCookie = () =>
    (document.cookie = 'csrftoken=; expires=Thu, 01 Jan 1970 00:00:00 GMT; path=/');

  beforeEach(() => {
    clearCookie();
    TestBed.configureTestingModule({
      providers: [
        provideHttpClient(withInterceptors([csrfInterceptor])),
        provideHttpClientTesting(),
      ],
    });
    http = TestBed.inject(HttpClient);
    backend = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    backend.verify();
    clearCookie();
  });

  it('leaves GET requests alone', () => {
    setCookie('abc');
    http.get('/api/jobs/').subscribe();
    const req = backend.expectOne('/api/jobs/');
    expect(req.request.headers.has(CSRF_HEADER)).toBe(false);
    req.flush([]);
  });

  it('sends the cookie value back as X-CSRFToken on a POST', () => {
    setCookie('abc');
    http.post('/api/auth/login/', {}).subscribe();
    const req = backend.expectOne('/api/auth/login/');
    expect(req.request.headers.get(CSRF_HEADER)).toBe('abc');
    req.flush({});
  });

  it('fetches the cookie first when it is missing', () => {
    http.delete('/api/destinations/1/').subscribe();

    const csrf = backend.expectOne(CSRF_URL);
    expect(csrf.request.method).toBe('GET');
    setCookie('fresh'); // what Django's Set-Cookie does in a real browser
    csrf.flush({});

    const req = backend.expectOne('/api/destinations/1/');
    expect(req.request.headers.get(CSRF_HEADER)).toBe('fresh');
    req.flush(null);
  });

  it('never sends the token to another site', () => {
    setCookie('abc');
    http.post('https://example.com/hook', {}).subscribe();
    const req = backend.expectOne('https://example.com/hook');
    expect(req.request.headers.has(CSRF_HEADER)).toBe(false);
    req.flush({});
  });
});

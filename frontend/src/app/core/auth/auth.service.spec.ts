import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';

import { USER } from '../../../testing/fixtures';
import { AuthService } from './auth.service';

describe('AuthService', () => {
  let auth: AuthService;
  let backend: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [provideHttpClient(), provideHttpClientTesting()],
    });
    auth = TestBed.inject(AuthService);
    backend = TestBed.inject(HttpTestingController);
    document.cookie = 'csrftoken=t; path=/';
  });

  afterEach(() => backend.verify());

  it('starts with nobody logged in', () => {
    expect(auth.user()).toBeNull();
  });

  it('remembers the user after me()', () => {
    auth.me().subscribe();
    backend.expectOne('/api/auth/me/').flush(USER);
    expect(auth.user()).toEqual(USER);
  });

  it('posts the email and password to log in', () => {
    auth.login('sara@example.com', 'secret').subscribe();
    const req = backend.expectOne('/api/auth/login/');
    expect(req.request.method).toBe('POST');
    expect(req.request.body).toEqual({ email: 'sara@example.com', password: 'secret' });
    req.flush(USER);
    expect(auth.user()).toEqual(USER);
  });

  it('posts to sign up', () => {
    auth.signup('new@example.com', 'secret').subscribe();
    const req = backend.expectOne('/api/auth/signup/');
    expect(req.request.method).toBe('POST');
    req.flush({ ...USER, email: 'new@example.com' });
    expect(auth.user()?.email).toBe('new@example.com');
  });

  it('forgets the user after logging out', () => {
    auth.me().subscribe();
    backend.expectOne('/api/auth/me/').flush(USER);
    auth.logout().subscribe();
    backend.expectOne('/api/auth/logout/').flush(null, { status: 204, statusText: 'No Content' });
    expect(auth.user()).toBeNull();
  });
});

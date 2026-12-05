import { Component } from '@angular/core';
import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { provideRouter, Router, RouterOutlet } from '@angular/router';
import { RouterTestingHarness } from '@angular/router/testing';

import { USER } from '../../../testing/fixtures';
import { authGuard } from './auth.guard';

@Component({ template: 'private page' })
class PrivatePage {}

@Component({ template: 'login page' })
class LoginPage {}

@Component({ imports: [RouterOutlet], template: '<router-outlet />' })
class Frame {}

describe('authGuard', () => {
  let backend: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [
        provideHttpClient(),
        provideHttpClientTesting(),
        provideRouter([
          { path: 'login', component: LoginPage },
          {
            path: '',
            component: Frame,
            canActivateChild: [authGuard],
            children: [{ path: 'dashboard', component: PrivatePage }],
          },
        ]),
      ],
    });
    backend = TestBed.inject(HttpTestingController);
  });

  it('lets a logged-in user through', async () => {
    const harness = await RouterTestingHarness.create();
    const navigation = harness.navigateByUrl('/dashboard');
    (await vi.waitFor(() => backend.expectOne('/api/auth/me/'))).flush(USER);
    await navigation;
    expect(TestBed.inject(Router).url).toBe('/dashboard');
    expect(harness.routeNativeElement?.textContent).toContain('private page');
  });

  it('sends a logged-out visitor to the login page', async () => {
    const harness = await RouterTestingHarness.create();
    const navigation = harness.navigateByUrl('/dashboard');
    (await vi.waitFor(() => backend.expectOne('/api/auth/me/'))).flush(
      { detail: 'Not logged in.' },
      { status: 403, statusText: 'Forbidden' },
    );
    await navigation;
    expect(TestBed.inject(Router).url).toBe('/login');
  });
});

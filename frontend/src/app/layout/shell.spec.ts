import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { Component } from '@angular/core';
import { TestBed } from '@angular/core/testing';
import { provideRouter, Router } from '@angular/router';
import { RouterTestingHarness } from '@angular/router/testing';

import { AuthService } from '../core/auth/auth.service';
import { DEMO_USER, USER } from '../../testing/fixtures';
import { Shell } from './shell';

@Component({ template: '<h1>Page</h1>' })
class Page {}

describe('Shell', () => {
  let backend: HttpTestingController;

  async function open(url: string, user = USER) {
    TestBed.configureTestingModule({
      providers: [
        provideHttpClient(),
        provideHttpClientTesting(),
        provideRouter([
          { path: 'login', component: Page },
          {
            path: '',
            component: Shell,
            children: [
              { path: 'dashboard', component: Page },
              { path: 'jobs', component: Page },
              { path: 'jobs/:id', component: Page },
            ],
          },
        ]),
      ],
    });
    backend = TestBed.inject(HttpTestingController);
    const auth = TestBed.inject(AuthService);
    auth.me().subscribe();
    backend.expectOne('/api/auth/me/').flush(user);
    const harness = await RouterTestingHarness.create(url);
    return harness.fixture.nativeElement as HTMLElement;
  }

  const link = (root: HTMLElement, label: string) =>
    [...root.querySelectorAll('nav a')].find((a) => a.textContent?.trim() === label)!;

  it('shows the five nav links in order', async () => {
    const root = await open('/dashboard');
    expect([...root.querySelectorAll('nav a')].map((a) => a.textContent?.trim())).toEqual([
      'Dashboard',
      'Scripts',
      'Jobs',
      'Destinations',
      'API keys',
    ]);
  });

  it('marks the current section bold, also on a nested page', async () => {
    const root = await open('/jobs/42');
    expect(link(root, 'Jobs').className).toContain('font-semibold');
    expect(link(root, 'Dashboard').className).toContain('text-neutral-500');
  });

  it('shows the demo banner only to the demo account', async () => {
    expect((await open('/dashboard')).textContent).not.toContain('read-only demo account');
    TestBed.resetTestingModule();
    expect((await open('/dashboard', DEMO_USER)).textContent).toContain('read-only demo account');
  });

  it('logs out and goes to the login page', async () => {
    const root = await open('/dashboard');
    (root.querySelector('nav button') as HTMLButtonElement).click();
    backend.expectOne('/api/auth/logout/').flush(null, { status: 204, statusText: 'No Content' });
    await vi.waitFor(() => expect(TestBed.inject(Router).url).toBe('/login'));
  });
});

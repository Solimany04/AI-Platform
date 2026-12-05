import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { ComponentFixture, TestBed } from '@angular/core/testing';

import { AuthService } from '../../core/auth/auth.service';
import { API_KEY, DEMO_USER, USER } from '../../../testing/fixtures';
import { ApiKeysPage } from './api-keys-page';

describe('ApiKeysPage', () => {
  let backend: HttpTestingController;
  let fixture: ComponentFixture<ApiKeysPage>;
  let root: HTMLElement;

  const REVOKED = {
    ...API_KEY,
    id: 'k0',
    name: 'old script',
    last_used_at: '2026-12-01T10:00:00Z',
    revoked_at: '2026-12-02T06:35:00Z',
  };

  beforeEach(() => {
    document.cookie = 'csrftoken=t; path=/';
    TestBed.configureTestingModule({
      providers: [provideHttpClient(), provideHttpClientTesting()],
    });
    backend = TestBed.inject(HttpTestingController);
  });

  afterEach(() => backend.verify());

  async function render(user = USER, list = [API_KEY, REVOKED]) {
    TestBed.inject(AuthService).me().subscribe();
    backend.expectOne('/api/auth/me/').flush(user);
    fixture = TestBed.createComponent(ApiKeysPage);
    root = fixture.nativeElement;
    backend.expectOne('/api/api-keys/').flush(list);
    await fixture.whenStable();
  }

  const button = (label: string) =>
    [...root.querySelectorAll('button')].find((b) => b.textContent?.trim() === label);

  it('lists keys: prefix, dates, revoked ones struck through', async () => {
    await render();
    const [active, revoked] = root.querySelectorAll('ul > li');
    expect(active.textContent).toContain('aip_SJcW...');
    expect(active.textContent).toContain('never used');
    expect(active.textContent).toContain('Revoke');
    expect(revoked.querySelector('p')?.className).toContain('line-through');
    expect(revoked.textContent).toContain(
      `last used ${new Date(REVOKED.last_used_at).toLocaleString()}`,
    );
    expect(revoked.textContent).toContain('· revoked');
    expect(revoked.querySelector('button')).toBeNull();
    expect(root.querySelector('a')?.getAttribute('href')).toBe('/api/v1/docs/');
  });

  it('creates a key and shows it once', async () => {
    await render(USER, []);
    expect(root.textContent).toContain('No keys yet.');
    expect(button('Create key')!.disabled).toBe(true);
    const input = root.querySelector<HTMLInputElement>('input')!;
    input.value = 'my study app';
    input.dispatchEvent(new Event('input'));
    await fixture.whenStable();
    button('Create key')!.click();

    const req = backend.expectOne({ method: 'POST', url: '/api/api-keys/' });
    expect(req.request.body).toEqual({ name: 'my study app' });
    req.flush({ ...API_KEY, key: 'aip_SJcWOjL002ECO554' });
    backend.expectOne('/api/api-keys/').flush([API_KEY]);
    await fixture.whenStable();

    expect(root.textContent).toContain('Copy your key now');
    expect(root.querySelector('app-new-key-box code')?.textContent?.trim()).toBe(
      'aip_SJcWOjL002ECO554',
    );
    expect(input.value).toBe('');

    button('I saved it')!.click();
    await fixture.whenStable();
    expect(root.textContent).not.toContain('Copy your key now');
  });

  it('copies the key to the clipboard', async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, 'clipboard', { value: { writeText }, configurable: true });
    await render(USER, []);
    const input = root.querySelector<HTMLInputElement>('input')!;
    input.value = 'app';
    input.dispatchEvent(new Event('input'));
    await fixture.whenStable();
    button('Create key')!.click();
    backend
      .expectOne({ method: 'POST', url: '/api/api-keys/' })
      .flush({ ...API_KEY, key: 'aip_x' });
    backend.expectOne('/api/api-keys/').flush([API_KEY]);
    await fixture.whenStable();

    button('Copy')!.click();
    await vi.waitFor(() => expect(button('Copied')).toBeDefined());
    expect(writeText).toHaveBeenCalledWith('aip_x');
  });

  it('revokes a key', async () => {
    await render();
    button('Revoke')!.click();
    backend
      .expectOne({ method: 'POST', url: '/api/api-keys/k1/revoke/' })
      .flush({ ...API_KEY, revoked_at: '2026-12-05T12:00:00Z' });
    backend.expectOne('/api/api-keys/').flush([{ ...API_KEY, revoked_at: '2026-12-05T12:00:00Z' }]);
    await fixture.whenStable();
    expect(button('Revoke')).toBeUndefined();
  });

  it('shows a failed revoke', async () => {
    await render();
    button('Revoke')!.click();
    backend
      .expectOne('/api/api-keys/k1/revoke/')
      .flush({ detail: 'Not found.' }, { status: 404, statusText: 'Not Found' });
    await fixture.whenStable();
    expect(root.textContent).toContain('Not found.');
  });

  it('lets the demo account look but not create or revoke', async () => {
    await render(DEMO_USER);
    expect(root.querySelector('form')).toBeNull();
    expect(button('Revoke')).toBeUndefined();
    expect(root.textContent).toContain('my study app');
  });
});

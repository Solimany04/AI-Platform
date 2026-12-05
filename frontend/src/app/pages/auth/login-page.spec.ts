import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { provideRouter, Router } from '@angular/router';

import { USER } from '../../../testing/fixtures';
import { LoginPage } from './login-page';

describe('LoginPage', () => {
  let backend: HttpTestingController;
  let router: Router;

  beforeEach(() => {
    document.cookie = 'csrftoken=t; path=/';
    TestBed.configureTestingModule({
      providers: [provideHttpClient(), provideHttpClientTesting(), provideRouter([])],
    });
    backend = TestBed.inject(HttpTestingController);
    router = TestBed.inject(Router);
    vi.spyOn(router, 'navigateByUrl').mockResolvedValue(true);
  });

  afterEach(() => backend.verify());

  async function render() {
    const fixture = TestBed.createComponent(LoginPage);
    await fixture.whenStable();
    return fixture;
  }

  function fill(root: HTMLElement, email: string, password: string) {
    const [emailInput, passwordInput] = root.querySelectorAll('input');
    emailInput.value = email;
    emailInput.dispatchEvent(new Event('input'));
    passwordInput.value = password;
    passwordInput.dispatchEvent(new Event('input'));
  }

  const submit = (root: HTMLElement) =>
    (root.querySelector('button[type=submit]') as HTMLButtonElement).click();

  it('logs in and goes to the dashboard', async () => {
    const fixture = await render();
    const root = fixture.nativeElement as HTMLElement;
    fill(root, 'sara@example.com', 'secret');
    submit(root);

    const req = backend.expectOne('/api/auth/login/');
    expect(req.request.body).toEqual({ email: 'sara@example.com', password: 'secret' });
    await fixture.whenStable();
    expect(root.querySelector('button[type=submit]')?.textContent).toContain('Please wait...');
    req.flush(USER);
    expect(router.navigateByUrl).toHaveBeenCalledWith('/dashboard');
  });

  it("shows Django's field errors under the right input", async () => {
    const fixture = await render();
    const root = fixture.nativeElement as HTMLElement;
    fill(root, 'bad', 'x');
    submit(root);
    backend
      .expectOne('/api/auth/login/')
      .flush(
        { email: ['Enter a valid email address.'], non_field_errors: ['Wrong email or password.'] },
        { status: 400, statusText: 'Bad Request' },
      );
    await fixture.whenStable();

    const labels = root.querySelectorAll('label');
    expect(labels[0].textContent).toContain('Enter a valid email address.');
    expect(root.querySelector('form')?.textContent).toContain('Wrong email or password.');
    expect(router.navigateByUrl).not.toHaveBeenCalled();
    expect(root.querySelector('button[type=submit]')?.textContent?.trim()).toBe('Log in');
  });

  it('shows a general error when the server is down', async () => {
    const fixture = await render();
    const root = fixture.nativeElement as HTMLElement;
    submit(root);
    backend.expectOne('/api/auth/login/').error(new ProgressEvent('error'));
    await fixture.whenStable();
    expect(root.textContent).toContain('Something went wrong. Try again.');
  });

  it('logs in as the demo user and opens the jobs page', async () => {
    const fixture = await render();
    const root = fixture.nativeElement as HTMLElement;
    const demo = [...root.querySelectorAll('button')].find((b) =>
      b.textContent?.includes('demo user'),
    )!;
    demo.click();
    const req = backend.expectOne('/api/auth/login/');
    expect(req.request.body).toEqual({ email: 'demo@example.com', password: 'try-the-demo' });
    req.flush({ ...USER, is_demo: true });
    expect(router.navigateByUrl).toHaveBeenCalledWith('/jobs');
  });

  it('explains a failed demo login', async () => {
    const fixture = await render();
    const root = fixture.nativeElement as HTMLElement;
    [...root.querySelectorAll('button')].find((b) => b.textContent?.includes('demo user'))!.click();
    backend.expectOne('/api/auth/login/').flush(null, { status: 502, statusText: 'Bad Gateway' });
    await fixture.whenStable();
    expect(root.textContent).toContain('The server may be waking up');
  });
});

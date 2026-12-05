import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { provideRouter, Router } from '@angular/router';

import { USER } from '../../../testing/fixtures';
import { SignupPage } from './signup-page';

describe('SignupPage', () => {
  it('signs up and goes to the dashboard', async () => {
    document.cookie = 'csrftoken=t; path=/';
    TestBed.configureTestingModule({
      providers: [provideHttpClient(), provideHttpClientTesting(), provideRouter([])],
    });
    const router = TestBed.inject(Router);
    vi.spyOn(router, 'navigateByUrl').mockResolvedValue(true);
    const fixture = TestBed.createComponent(SignupPage);
    await fixture.whenStable();
    const root = fixture.nativeElement as HTMLElement;

    expect(root.querySelector('h1')?.textContent).toBe('Create your account');
    expect(root.querySelector('input[type=password]')?.getAttribute('autocomplete')).toBe(
      'new-password',
    );
    (root.querySelector('button[type=submit]') as HTMLButtonElement).click();
    TestBed.inject(HttpTestingController).expectOne('/api/auth/signup/').flush(USER);
    expect(router.navigateByUrl).toHaveBeenCalledWith('/dashboard');
  });
});

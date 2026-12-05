import { Component, inject, signal } from '@angular/core';
import { Router } from '@angular/router';

import { AuthService } from '../../core/auth/auth.service';
import { AuthForm } from './auth-form';

// The public, read-only demo account (D-24). Not a secret: the server
// rebuilds it on every deploy and refuses any change it tries to make.
export const DEMO_EMAIL = 'demo@example.com';
export const DEMO_PASSWORD = 'try-the-demo';

@Component({
  selector: 'app-login-page',
  imports: [AuthForm],
  templateUrl: './login-page.html',
})
export class LoginPage {
  private readonly auth = inject(AuthService);
  private readonly router = inject(Router);

  protected readonly demoEmail = DEMO_EMAIL;
  protected readonly demoPassword = DEMO_PASSWORD;
  protected readonly login = (email: string, password: string) => this.auth.login(email, password);

  protected readonly demoBusy = signal(false);
  protected readonly demoFailed = signal(false);

  protected loginAsDemo(): void {
    this.demoBusy.set(true);
    this.demoFailed.set(false);
    this.auth.login(DEMO_EMAIL, DEMO_PASSWORD).subscribe({
      next: () => this.router.navigateByUrl('/jobs'),
      error: () => {
        this.demoFailed.set(true);
        this.demoBusy.set(false);
      },
    });
  }
}

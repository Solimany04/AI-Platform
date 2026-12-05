import { Component, inject } from '@angular/core';

import { AuthService } from '../../core/auth/auth.service';
import { AuthForm } from './auth-form';

@Component({
  selector: 'app-signup-page',
  imports: [AuthForm],
  template: `
    <app-auth-form
      heading="Create your account"
      submitLabel="Sign up"
      [action]="signup"
      [footer]="{ text: 'Already have an account?', linkLabel: 'Log in', href: '/login' }"
    />
  `,
})
export class SignupPage {
  private readonly auth = inject(AuthService);
  protected readonly signup = (email: string, password: string) =>
    this.auth.signup(email, password);
}

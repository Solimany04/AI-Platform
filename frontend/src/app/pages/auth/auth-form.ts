import { Component, inject, input, signal } from '@angular/core';
import { NonNullableFormBuilder, ReactiveFormsModule } from '@angular/forms';
import { Router, RouterLink } from '@angular/router';
import { Observable } from 'rxjs';

import { FieldErrors, fieldErrors } from '../../core/api/api-error';
import { FieldError } from '../../shared/field-error';

export interface AuthFooter {
  text: string;
  linkLabel: string;
  href: string;
}

/**
 * One form for both sign up and log in. Shows Django's field errors under
 * the matching input, and general errors above the button. Anything placed
 * inside the tag (the demo login) shows under the footer.
 */
@Component({
  selector: 'app-auth-form',
  imports: [ReactiveFormsModule, RouterLink, FieldError],
  templateUrl: './auth-form.html',
})
export class AuthForm {
  private readonly router = inject(Router);

  readonly heading = input.required<string>();
  readonly submitLabel = input.required<string>();
  readonly action = input.required<(email: string, password: string) => Observable<unknown>>();
  readonly footer = input.required<AuthFooter>();

  protected readonly form = inject(NonNullableFormBuilder).group({
    email: '',
    password: '',
  });
  protected readonly errors = signal<FieldErrors>({});
  protected readonly busy = signal(false);

  protected readonly input =
    'mt-1 w-full rounded-md border border-neutral-300 bg-transparent px-3 py-2 outline-none focus:border-neutral-900 dark:border-neutral-700 dark:focus:border-neutral-100';

  protected submit(): void {
    const { email, password } = this.form.getRawValue();
    this.busy.set(true);
    this.errors.set({});
    this.action()(email, password).subscribe({
      next: () => this.router.navigateByUrl('/dashboard'),
      error: (err: unknown) => {
        const fields = fieldErrors(err);
        this.errors.set(
          Object.keys(fields).length
            ? fields
            : { non_field_errors: ['Something went wrong. Try again.'] },
        );
        this.busy.set(false);
      },
    });
  }
}

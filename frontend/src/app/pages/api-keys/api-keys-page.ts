import { Component, computed, inject, signal } from '@angular/core';
import { toSignal } from '@angular/core/rxjs-interop';
import { NonNullableFormBuilder, ReactiveFormsModule } from '@angular/forms';

import { errorText } from '../../core/api/api-error';
import { ApiKey } from '../../core/api/models';
import { ApiKeysService } from '../../core/api-keys/api-keys.service';
import { AuthService } from '../../core/auth/auth.service';
import { LocalTimePipe } from '../../shared/local-time.pipe';
import { buttonPrimary, buttonSecondary, card, errorBox } from '../../shared/ui';
import { NewKeyBox } from './new-key-box';

export const API_DOCS_URL = '/api/v1/docs/';

/** Make, list and revoke keys for the public API. The demo account can only look. */
@Component({
  selector: 'app-api-keys-page',
  imports: [ReactiveFormsModule, LocalTimePipe, NewKeyBox],
  templateUrl: './api-keys-page.html',
})
export class ApiKeysPage {
  private readonly apiKeys = inject(ApiKeysService);

  protected readonly user = inject(AuthService).user;
  protected readonly form = inject(NonNullableFormBuilder).group({ name: '' });
  private readonly name = toSignal(this.form.controls.name.valueChanges, { initialValue: '' });
  protected readonly hasName = computed(() => this.name().trim().length > 0);

  protected readonly list = signal<ApiKey[] | null>(null);
  /** The key just made, shown once. */
  protected readonly created = signal<ApiKey | null>(null);
  protected readonly error = signal('');
  protected readonly busy = signal(false);

  protected readonly docsUrl = API_DOCS_URL;
  protected readonly card = card;
  protected readonly buttonPrimary = buttonPrimary;
  protected readonly buttonSecondary = buttonSecondary;
  protected readonly errorBox = errorBox;

  constructor() {
    this.refresh();
  }

  protected refresh(): void {
    this.apiKeys.list().subscribe({
      next: (list) => this.list.set(list),
      error: () => this.list.set([]),
    });
  }

  protected create(): void {
    this.busy.set(true);
    this.error.set('');
    this.apiKeys.create(this.form.controls.name.value).subscribe({
      next: (key) => {
        this.created.set(key);
        this.form.reset();
        this.busy.set(false);
        this.refresh();
      },
      error: (err: unknown) => {
        this.error.set(errorText(err));
        this.busy.set(false);
      },
    });
  }

  protected revoke(key: ApiKey): void {
    this.error.set('');
    this.apiKeys.revoke(key.id).subscribe({
      next: () => this.refresh(),
      error: (err: unknown) => this.error.set(errorText(err)),
    });
  }
}

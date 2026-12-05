import { Component, computed, inject, signal } from '@angular/core';
import { toSignal } from '@angular/core/rxjs-interop';
import { NonNullableFormBuilder, ReactiveFormsModule } from '@angular/forms';

import { errorText } from '../../core/api/api-error';
import { Destination } from '../../core/api/models';
import { DestinationsService } from '../../core/destinations/destinations.service';
import { buttonPrimary, buttonSecondary, card, errorBox } from '../../shared/ui';
import { ChooseChat } from './choose-chat';

/** Connect Telegram bots, pick their chat, remove them. */
@Component({
  selector: 'app-destinations-page',
  imports: [ReactiveFormsModule, ChooseChat],
  templateUrl: './destinations-page.html',
})
export class DestinationsPage {
  private readonly destinations = inject(DestinationsService);

  protected readonly form = inject(NonNullableFormBuilder).group({ token: '', label: '' });
  private readonly token = toSignal(this.form.controls.token.valueChanges, { initialValue: '' });
  protected readonly hasToken = computed(() => this.token().trim().length > 0);

  protected readonly list = signal<Destination[] | null>(null);
  protected readonly error = signal('');
  protected readonly busy = signal(false);

  protected readonly card = card;
  protected readonly buttonPrimary = buttonPrimary;
  protected readonly buttonSecondary = buttonSecondary;
  protected readonly errorBox = errorBox;
  protected readonly input =
    'w-full rounded-md border border-neutral-300 bg-transparent px-3 py-1.5 text-sm dark:border-neutral-700';

  constructor() {
    this.refresh();
  }

  protected refresh(): void {
    this.destinations.list().subscribe({
      next: (list) => this.list.set(list),
      error: () => this.list.set([]),
    });
  }

  protected add(): void {
    const { token, label } = this.form.getRawValue();
    this.busy.set(true);
    this.error.set('');
    this.destinations.addTelegram(token.trim(), label).subscribe({
      next: () => {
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

  protected remove(destination: Destination): void {
    this.destinations.remove(destination.id).subscribe(() => this.refresh());
  }
}

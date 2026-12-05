import { Component, input, output, signal } from '@angular/core';

import { ApiKey } from '../../core/api/models';
import { buttonPrimary, buttonSecondary } from '../../shared/ui';

/** Shows a new key once, with a Copy button. */
@Component({
  selector: 'app-new-key-box',
  template: `
    <div
      class="mt-6 rounded-lg border border-green-300 bg-green-50 p-4 dark:border-green-800 dark:bg-green-950"
    >
      <p class="font-semibold">Copy your key now</p>
      <p class="mt-1 text-sm text-neutral-700 dark:text-neutral-300">
        This is the only time it is shown. The server keeps only a hash of it, so it cannot show it
        again.
      </p>
      <code
        class="mt-3 block break-all rounded bg-white p-3 font-mono text-sm dark:bg-neutral-900"
        >{{ apiKey().key }}</code
      >
      <div class="mt-3 flex gap-2">
        <button type="button" (click)="copy()" [class]="buttonPrimary">
          {{ copied() ? 'Copied' : 'Copy' }}
        </button>
        <button type="button" (click)="done.emit()" [class]="buttonSecondary">I saved it</button>
      </div>
    </div>
  `,
})
export class NewKeyBox {
  readonly apiKey = input.required<ApiKey>();
  readonly done = output<void>();

  protected readonly copied = signal(false);
  protected readonly buttonPrimary = buttonPrimary;
  protected readonly buttonSecondary = buttonSecondary;

  protected async copy(): Promise<void> {
    await navigator.clipboard.writeText(this.apiKey().key ?? '');
    this.copied.set(true);
  }
}

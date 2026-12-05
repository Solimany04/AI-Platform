import { HttpClient } from '@angular/common/http';
import { Component, inject, signal } from '@angular/core';

type Status = 'checking' | 'ok' | 'down';

const LABELS: Record<Status, string> = {
  checking: 'Checking the API...',
  ok: 'API is up',
  down: 'API is not reachable. Is Django running on port 8000?',
};

const COLORS: Record<Status, string> = {
  checking: 'text-neutral-500',
  ok: 'text-green-700 dark:text-green-400',
  down: 'text-red-700 dark:text-red-400',
};

/** Calls Django's health check through /api to prove the two halves are wired together. */
@Component({
  selector: 'app-api-status',
  template: `<p [class]="'mt-6 text-sm ' + colors[status()]">{{ labels[status()] }}</p>`,
})
export class ApiStatus {
  protected readonly status = signal<Status>('checking');
  protected readonly labels = LABELS;
  protected readonly colors = COLORS;

  constructor() {
    inject(HttpClient)
      .get<{ status: string }>('/api/health/')
      .subscribe({
        next: (body) => this.status.set(body.status === 'ok' ? 'ok' : 'down'),
        error: () => this.status.set('down'),
      });
  }
}

import { Component, computed, effect, inject, signal } from '@angular/core';
import { takeUntilDestroyed, toObservable } from '@angular/core/rxjs-interop';
import { catchError, EMPTY, interval, merge, of, Subject, switchMap, timer } from 'rxjs';

import { PairingCode, Worker } from '../../core/api/models';
import { WorkersService } from '../../core/workers/workers.service';
import { badge } from '../../shared/ui';

export const WORKER_STATUS_STYLE: Record<Worker['status'], string> = {
  online: 'bg-green-100 text-green-800 dark:bg-green-900/40 dark:text-green-300',
  offline: 'bg-neutral-100 text-neutral-700 dark:bg-neutral-800 dark:text-neutral-300',
  revoked: 'bg-red-100 text-red-800 dark:bg-red-900/40 dark:text-red-300',
};

/** How often the list refreshes, so online/offline stays current. */
export const REFRESH_MS = 5000;
/** How often it looks for the new PC while a pairing code is on screen. */
export const PAIRING_REFRESH_MS = 3000;

/** Lists the user's PCs and walks them through pairing a new one. */
@Component({
  selector: 'app-workers-panel',
  templateUrl: './workers-panel.html',
})
export class WorkersPanel {
  private readonly workers = inject(WorkersService);

  protected readonly list = signal<Worker[] | null>(null);
  protected readonly pairing = signal<PairingCode | null>(null);
  /** How many workers there were when the code was made. */
  private readonly countAtPairing = signal(0);

  protected readonly statusStyle = WORKER_STATUS_STYLE;
  protected readonly badge = badge;

  protected readonly pairCommand = computed(() => {
    const code = this.pairing();
    if (!code) return '';
    return `aiplatform-worker pair ${code.server ? `--server ${code.server} ` : ''}${code.code}`;
  });

  private readonly reload = new Subject<void>();

  constructor() {
    const whilePairing = toObservable(this.pairing).pipe(
      switchMap((code) => (code ? interval(PAIRING_REFRESH_MS) : EMPTY)),
    );
    merge(timer(0, REFRESH_MS), whilePairing, this.reload)
      .pipe(
        switchMap(() => this.workers.list().pipe(catchError(() => of([] as Worker[])))),
        takeUntilDestroyed(),
      )
      .subscribe((list) => this.list.set(list));

    // The new PC showed up: the code box has done its job.
    effect(() => {
      const list = this.list();
      if (this.pairing() && list && list.length > this.countAtPairing()) {
        this.pairing.set(null);
      }
    });
  }

  protected addWorker(): void {
    this.workers.newCode().subscribe((code) => {
      this.countAtPairing.set(this.list()?.length ?? 0);
      this.pairing.set(code);
    });
  }

  protected revoke(worker: Worker): void {
    this.workers.revoke(worker.id).subscribe(() => this.reload.next());
  }

  protected modelText(worker: Worker): string {
    return (
      worker.models
        .filter((m) => m.is_available)
        .map((m) => `${m.name} (${m.runtime})`)
        .join(', ') || 'none reported yet'
    );
  }
}

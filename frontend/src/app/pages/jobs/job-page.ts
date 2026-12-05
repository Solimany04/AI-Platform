import { Component, computed, inject, input, signal } from '@angular/core';
import { takeUntilDestroyed, toObservable } from '@angular/core/rxjs-interop';
import { RouterLink } from '@angular/router';
import {
  catchError,
  distinctUntilChanged,
  EMPTY,
  interval,
  merge,
  of,
  Subject,
  switchMap,
} from 'rxjs';

import { errorText } from '../../core/api/api-error';
import { Delivery, DeliveryStatus, JobDetail } from '../../core/api/models';
import { DestinationsService } from '../../core/destinations/destinations.service';
import { JobsService } from '../../core/jobs/jobs.service';
import { LocalTimePipe } from '../../shared/local-time.pipe';
import { badge, buttonSecondary, card, errorBox, JOB_STATUS_STYLE } from '../../shared/ui';
import { deliveryText, jobIsOpen, progressPct } from './delivery-text';

/** How often an open job refreshes. */
export const JOB_REFRESH_MS = 3000;

const LEVEL_STYLE = {
  info: 'text-neutral-700 dark:text-neutral-300',
  warning: 'text-amber-700 dark:text-amber-400',
  error: 'text-red-700 dark:text-red-400',
};

const DELIVERY_STYLE: Record<DeliveryStatus, string> = {
  pending: 'bg-neutral-100 text-neutral-700 dark:bg-neutral-800 dark:text-neutral-300',
  sending: 'bg-blue-100 text-blue-800 dark:bg-blue-900/40 dark:text-blue-300',
  sent: 'bg-green-100 text-green-800 dark:bg-green-900/40 dark:text-green-300',
  failed: 'bg-red-100 text-red-800 dark:bg-red-900/40 dark:text-red-300',
};

/** One quiz job: status, details, Telegram deliveries, polls and progress log. */
@Component({
  selector: 'app-job-page',
  imports: [RouterLink, LocalTimePipe],
  templateUrl: './job-page.html',
})
export class JobPage {
  private readonly jobs = inject(JobsService);
  private readonly destinations = inject(DestinationsService);

  /** From the URL, /jobs/:id. */
  readonly id = input.required<string>();

  protected readonly job = signal<JobDetail | null>(null);
  protected readonly error = signal('');
  protected readonly open = computed(() => jobIsOpen(this.job()));
  protected readonly pct = computed(() => {
    const job = this.job();
    return job ? progressPct(job) : 0;
  });
  protected readonly inputNames = computed(
    () =>
      this.job()
        ?.attachments.map((a) => a.original_name)
        .join(', ') || '-',
  );

  protected readonly card = card;
  protected readonly badge = badge;
  protected readonly errorBox = errorBox;
  protected readonly buttonSecondary = buttonSecondary;
  protected readonly statusStyle = JOB_STATUS_STYLE;
  protected readonly levelStyle = LEVEL_STYLE;
  protected readonly deliveryStyle = DELIVERY_STYLE;
  protected readonly deliveryText = deliveryText;

  private readonly reload = new Subject<void>();

  constructor() {
    // Load now, after a retry, and every 3 seconds while the job can still change.
    const ticks = toObservable(this.open).pipe(
      distinctUntilChanged(),
      switchMap((open) => (open ? interval(JOB_REFRESH_MS) : EMPTY)),
    );
    toObservable(this.id)
      .pipe(
        switchMap((id) =>
          merge(of(null), this.reload, ticks).pipe(
            switchMap(() =>
              this.jobs.get(id).pipe(
                catchError((err: unknown) => {
                  this.error.set(errorText(err));
                  return EMPTY;
                }),
              ),
            ),
          ),
        ),
        takeUntilDestroyed(),
      )
      .subscribe((job) => this.job.set(job));
  }

  protected cancel(): void {
    this.jobs.cancel(this.id()).subscribe({
      next: (job) => this.job.set(job),
      error: (err: unknown) => this.error.set(errorText(err)),
    });
  }

  protected retry(delivery: Delivery): void {
    this.destinations.retryDelivery(delivery.id).subscribe({
      next: () => this.reload.next(),
      error: (err: unknown) => this.error.set(errorText(err)),
    });
  }
}

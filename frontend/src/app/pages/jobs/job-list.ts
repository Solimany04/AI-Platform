import { Component, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { RouterLink } from '@angular/router';
import { catchError, of, switchMap, timer } from 'rxjs';

import { Job } from '../../core/api/models';
import { JobsService } from '../../core/jobs/jobs.service';
import { LocalTimePipe } from '../../shared/local-time.pipe';
import { badge, card, JOB_STATUS_STYLE } from '../../shared/ui';

/** How often the list refreshes, so status changes show up. */
export const JOB_LIST_REFRESH_MS = 5000;

@Component({
  selector: 'app-job-list',
  imports: [RouterLink, LocalTimePipe],
  templateUrl: './job-list.html',
})
export class JobList {
  protected readonly list = signal<Job[] | null>(null);
  protected readonly card = card;
  protected readonly badge = badge;
  protected readonly statusStyle = JOB_STATUS_STYLE;

  constructor() {
    const jobs = inject(JobsService);
    timer(0, JOB_LIST_REFRESH_MS)
      .pipe(
        switchMap(() => jobs.list().pipe(catchError(() => of([] as Job[])))),
        takeUntilDestroyed(),
      )
      .subscribe((list) => this.list.set(list));
  }
}

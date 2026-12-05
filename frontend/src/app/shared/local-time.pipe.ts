import { Pipe, PipeTransform } from '@angular/core';

/**
 * Shows an ISO time from the API in the visitor's own locale and time
 * zone, like `new Date(iso).toLocaleString()` did in the Next.js pages.
 * `{{ job.queued_at | localTime }}` gives date and time;
 * `{{ event.created_at | localTime: 'time' }}` gives only the time.
 */
@Pipe({ name: 'localTime' })
export class LocalTimePipe implements PipeTransform {
  transform(iso: string | null | undefined, part: 'datetime' | 'time' = 'datetime'): string {
    if (!iso) return '';
    const date = new Date(iso);
    return part === 'time' ? date.toLocaleTimeString() : date.toLocaleString();
  }
}

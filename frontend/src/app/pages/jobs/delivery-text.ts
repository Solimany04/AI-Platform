import { Delivery, JobDetail } from '../../core/api/models';

/** One line on how far a job's polls have got to a Telegram chat. */
export function deliveryText(d: Delivery, job: JobDetail): string {
  const running = job.status === 'queued' || job.status === 'running';
  // While the PC works, polls go out one by one as each is ready.
  const total = running ? (job.question_count ?? 0) : (job.polls?.length ?? 0);
  if (d.status === 'pending') {
    if (!running) return 'Not sent.';
    return d.sent_count
      ? `Sent ${d.sent_count} of ${total} so far; the rest follow as your PC makes them.`
      : 'Each poll goes out as soon as your PC makes it.';
  }
  if (d.status === 'sending') return `Sending: ${d.sent_count} of ${total} polls.`;
  if (d.status === 'sent') return `Sent ${d.sent_count} polls.`;
  return `Stopped after ${d.sent_count} of ${total} polls. ${d.last_error}`;
}

/** True while the job runs or its polls are still going out, so the page keeps refreshing. */
export function jobIsOpen(job: JobDetail | null): boolean {
  if (!job) return false;
  return (
    job.status === 'queued' ||
    job.status === 'running' ||
    job.deliveries.some((d) => d.status === 'pending' || d.status === 'sending')
  );
}

/** The newest event that carries a percentage drives the progress bar. */
export function progressPct(job: JobDetail): number {
  return [...job.events].reverse().find((e) => e.progress_pct !== null)?.progress_pct ?? 0;
}

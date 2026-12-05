import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { ComponentFixture, TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';

import { JobDetail } from '../../core/api/models';
import { DELIVERY, JOB_DETAIL } from '../../../testing/fixtures';
import { JOB_REFRESH_MS, JobPage } from './job-page';

describe('JobPage', () => {
  let backend: HttpTestingController;
  let fixture: ComponentFixture<JobPage>;
  let root: HTMLElement;

  beforeEach(() => {
    vi.useFakeTimers();
    document.cookie = 'csrftoken=t; path=/';
    TestBed.configureTestingModule({
      providers: [provideHttpClient(), provideHttpClientTesting(), provideRouter([])],
    });
    backend = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    fixture.destroy();
    vi.useRealTimers();
    backend.verify();
  });

  async function settle() {
    await vi.advanceTimersByTimeAsync(0);
    await fixture.whenStable();
  }

  async function open(job: JobDetail) {
    fixture = TestBed.createComponent(JobPage);
    fixture.componentRef.setInput('id', job.id);
    root = fixture.nativeElement;
    await settle();
    backend.expectOne(`/api/jobs/${job.id}/`).flush(job);
    await settle();
  }

  const button = (label: string) =>
    [...root.querySelectorAll('button')].find((b) => b.textContent?.trim() === label);

  it('shows a finished job: details, delivery, polls with the right answer, progress', async () => {
    await open(JOB_DETAIL);
    const text = root.textContent ?? '';
    expect(root.querySelector('span.rounded-full')?.textContent).toBe('succeeded');
    expect(text).toContain('pasted.txt');
    expect(text).toContain('Version 1');
    expect(text).toContain('Test laptop');
    expect(text).toContain(new Date(JOB_DETAIL.finished_at!).toLocaleString());
    expect(text).toContain('Sent 2 polls.');
    expect(text).toContain('Polls (2)');
    const correct = root.querySelectorAll('ol li li.font-medium');
    expect([...correct].map((li) => li.textContent?.trim())).toEqual(['Cairo', 'Mars']);
    expect(text).toContain('Iron oxide on its surface makes it look red.');
    expect(text).toContain('Question 2 of 2 (50%)');
    expect(button('Cancel job')).toBeUndefined();
  });

  it('does not refresh a finished job', async () => {
    await open(JOB_DETAIL);
    await vi.advanceTimersByTimeAsync(JOB_REFRESH_MS * 3);
    backend.expectNone('/api/jobs/j1/');
  });

  it('refreshes a running job every 3 seconds and stops when it finishes', async () => {
    const running: JobDetail = {
      ...JOB_DETAIL,
      status: 'running',
      polls: null,
      finished_at: null,
      deliveries: [],
      events: [{ ...JOB_DETAIL.events[1] }],
    };
    await open(running);
    const bar = root.querySelector<HTMLElement>('[role=progressbar] div')!;
    expect(bar.style.width).toBe('50%');
    expect(button('Cancel job')).toBeDefined();

    await vi.advanceTimersByTimeAsync(JOB_REFRESH_MS);
    backend.expectOne('/api/jobs/j1/').flush(JOB_DETAIL);
    await settle();
    expect(root.querySelector('[role=progressbar]')).toBeNull();

    await vi.advanceTimersByTimeAsync(JOB_REFRESH_MS * 2);
    backend.expectNone('/api/jobs/j1/');
  });

  it('tells you to start the worker while queued', async () => {
    await open({ ...JOB_DETAIL, status: 'queued', worker_name: null, polls: null, deliveries: [] });
    expect(root.textContent).toContain('Not picked up yet');
    expect(root.textContent).toContain('aiplatform-worker run');
  });

  it('cancels the job', async () => {
    await open({ ...JOB_DETAIL, status: 'queued', polls: null, deliveries: [] });
    button('Cancel job')!.click();
    backend
      .expectOne({ method: 'POST', url: '/api/jobs/j1/cancel/' })
      .flush({ ...JOB_DETAIL, status: 'cancelled', polls: null, deliveries: [] });
    await settle();
    expect(root.querySelector('span.rounded-full')?.textContent).toBe('cancelled');
    expect(button('Cancel job')).toBeUndefined();
  });

  it('retries a failed delivery and reloads', async () => {
    const failed = {
      ...DELIVERY,
      status: 'failed' as const,
      sent_count: 1,
      last_error: 'Blocked.',
    };
    await open({ ...JOB_DETAIL, deliveries: [failed] });
    expect(root.textContent).toContain('Stopped after 1 of 2 polls. Blocked.');
    button('Retry')!.click();
    backend
      .expectOne({ method: 'POST', url: '/api/deliveries/dl1/retry/' })
      .flush({ ...failed, status: 'pending' });
    backend.expectOne('/api/jobs/j1/').flush(JOB_DETAIL);
    await settle();
    expect(root.textContent).toContain('Sent 2 polls.');
  });

  it('shows the job error message and where a Telegram job came from', async () => {
    await open({
      ...JOB_DETAIL,
      status: 'failed',
      source: 'telegram',
      reply_chat_title: 'Study group',
      error_message: 'Traceback: boom',
      polls: null,
    });
    expect(root.textContent).toContain('Telegram (Study group)');
    expect(root.querySelector('pre')?.textContent).toBe('Traceback: boom');
  });

  it('shows an error when the job cannot be loaded', async () => {
    fixture = TestBed.createComponent(JobPage);
    fixture.componentRef.setInput('id', 'missing');
    root = fixture.nativeElement;
    await settle();
    backend
      .expectOne('/api/jobs/missing/')
      .flush({ detail: 'Not found.' }, { status: 404, statusText: 'Not Found' });
    await settle();
    expect(root.textContent).toContain('Not found.');
  });
});

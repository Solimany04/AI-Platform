import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { ComponentFixture, TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';

import { JOB } from '../../../testing/fixtures';
import { JOB_LIST_REFRESH_MS, JobList } from './job-list';

describe('JobList', () => {
  let backend: HttpTestingController;
  let fixture: ComponentFixture<JobList>;
  let root: HTMLElement;

  beforeEach(async () => {
    vi.useFakeTimers();
    TestBed.configureTestingModule({
      providers: [provideHttpClient(), provideHttpClientTesting(), provideRouter([])],
    });
    backend = TestBed.inject(HttpTestingController);
    fixture = TestBed.createComponent(JobList);
    root = fixture.nativeElement;
    await settle();
  });

  afterEach(() => {
    fixture.destroy();
    vi.useRealTimers();
  });

  async function settle() {
    await vi.advanceTimersByTimeAsync(0);
    await fixture.whenStable();
  }

  it('shows Loading, then No jobs yet', async () => {
    expect(root.textContent).toContain('Loading...');
    backend.expectOne('/api/jobs/').flush([]);
    await settle();
    expect(root.textContent).toContain('No jobs yet.');
  });

  it('links each job with its type, count, source, time and status', async () => {
    backend
      .expectOne('/api/jobs/')
      .flush([
        JOB,
        { ...JOB, id: 'j2', status: 'queued', source: 'telegram', question_count: null },
      ]);
    await settle();
    const links = root.querySelectorAll('a');
    expect(links[0].getAttribute('href')).toBe('/jobs/j1');
    expect(links[0].textContent).toContain('quiz');
    expect(links[0].textContent).toContain('· 2 questions');
    expect(links[0].textContent).toContain(new Date(JOB.queued_at).toLocaleString());
    expect(links[0].querySelector('span.rounded-full')?.textContent).toBe('succeeded');
    expect(links[1].textContent).toContain('· from Telegram');
    expect(links[1].textContent).not.toContain('questions');
    expect(links[1].querySelector('span.rounded-full')?.className).toContain('bg-amber-100');
  });

  it('refreshes every 5 seconds', async () => {
    backend.expectOne('/api/jobs/').flush([{ ...JOB, status: 'running' }]);
    await vi.advanceTimersByTimeAsync(JOB_LIST_REFRESH_MS);
    backend.expectOne('/api/jobs/').flush([JOB]);
    await settle();
    expect(root.textContent).toContain('succeeded');
  });
});

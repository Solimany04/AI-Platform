import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';

import { JOB, JOB_DETAIL } from '../../../testing/fixtures';
import { JobsService } from './jobs.service';

describe('JobsService', () => {
  let service: JobsService;
  let backend: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [provideHttpClient(), provideHttpClientTesting()],
    });
    service = TestBed.inject(JobsService);
    backend = TestBed.inject(HttpTestingController);
  });

  afterEach(() => backend.verify());

  it('lists and gets jobs', () => {
    service.list().subscribe();
    backend.expectOne({ method: 'GET', url: '/api/jobs/' }).flush([JOB]);
    service.get('j1').subscribe();
    backend.expectOne({ method: 'GET', url: '/api/jobs/j1/' }).flush(JOB_DETAIL);
  });

  it('submits pasted text with the chosen destinations as a form', () => {
    service.submitQuiz({ text: 'Q1?' }, ['d1', 'd2']).subscribe();
    const req = backend.expectOne({ method: 'POST', url: '/api/jobs/' });
    const form = req.request.body as FormData;
    expect(form.get('task_type')).toBe('quiz');
    expect(form.get('text')).toBe('Q1?');
    expect(form.has('file')).toBe(false);
    expect(form.getAll('destinations')).toEqual(['d1', 'd2']);
    req.flush(JOB_DETAIL);
  });

  it('submits a .txt file', () => {
    const file = new File(['Q1?'], 'questions.txt', { type: 'text/plain' });
    service.submitQuiz({ file }).subscribe();
    const req = backend.expectOne('/api/jobs/');
    const form = req.request.body as FormData;
    expect((form.get('file') as File).name).toBe('questions.txt');
    expect(form.has('text')).toBe(false);
    req.flush(JOB_DETAIL);
  });

  it('cancels a job', () => {
    service.cancel('j1').subscribe();
    backend.expectOne({ method: 'POST', url: '/api/jobs/j1/cancel/' }).flush(JOB_DETAIL);
  });
});

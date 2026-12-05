import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';

import { SCRIPT } from '../../../testing/fixtures';
import { ScriptsService } from './scripts.service';

describe('ScriptsService', () => {
  let service: ScriptsService;
  let backend: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [provideHttpClient(), provideHttpClientTesting()],
    });
    service = TestBed.inject(ScriptsService);
    backend = TestBed.inject(HttpTestingController);
  });

  afterEach(() => backend.verify());

  it('lists versions and gets one with its code', () => {
    service.list().subscribe();
    backend.expectOne({ method: 'GET', url: '/api/scripts/' }).flush([SCRIPT]);
    service.get('s1').subscribe();
    backend.expectOne({ method: 'GET', url: '/api/scripts/s1/' }).flush(SCRIPT);
  });

  it('uploads the file and notes as a quiz script', () => {
    const file = new File(['def run(text, llm): ...'], 'quiz.py');
    service.upload(file, 'shorter').subscribe();
    const req = backend.expectOne({ method: 'POST', url: '/api/scripts/' });
    const form = req.request.body as FormData;
    expect(form.get('task_type')).toBe('quiz');
    expect((form.get('file') as File).name).toBe('quiz.py');
    expect(form.get('notes')).toBe('shorter');
    req.flush(SCRIPT);
  });

  it('activates a version', () => {
    service.activate('s1').subscribe();
    backend.expectOne({ method: 'POST', url: '/api/scripts/s1/activate/' }).flush(SCRIPT);
  });
});

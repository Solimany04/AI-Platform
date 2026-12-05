import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { ComponentFixture, TestBed } from '@angular/core/testing';
import { provideRouter, Router } from '@angular/router';

import { DESTINATION, JOB_DETAIL } from '../../../testing/fixtures';
import { NewQuizForm } from './new-quiz-form';

describe('NewQuizForm', () => {
  let backend: HttpTestingController;
  let router: Router;
  let fixture: ComponentFixture<NewQuizForm>;
  let root: HTMLElement;

  beforeEach(() => {
    document.cookie = 'csrftoken=t; path=/';
    TestBed.configureTestingModule({
      providers: [provideHttpClient(), provideHttpClientTesting(), provideRouter([])],
    });
    backend = TestBed.inject(HttpTestingController);
    router = TestBed.inject(Router);
    vi.spyOn(router, 'navigateByUrl').mockResolvedValue(true);
  });

  afterEach(() => backend.verify());

  async function render(destinations = [DESTINATION]) {
    fixture = TestBed.createComponent(NewQuizForm);
    root = fixture.nativeElement;
    backend.expectOne('/api/destinations/').flush(destinations);
    await fixture.whenStable();
  }

  const submitButton = () => root.querySelector('button[type=submit]') as HTMLButtonElement;
  const button = (label: string) =>
    [...root.querySelectorAll('button')].find((b) => b.textContent?.trim() === label)!;

  async function type(text: string) {
    const area = root.querySelector('textarea')!;
    area.value = text;
    area.dispatchEvent(new Event('input'));
    await fixture.whenStable();
  }

  it('keeps Submit off until there is text', async () => {
    await render();
    expect(submitButton().disabled).toBe(true);
    await type('   ');
    expect(submitButton().disabled).toBe(true);
    await type('What is 2 + 2?');
    expect(submitButton().disabled).toBe(false);
  });

  it('ticks every active destination and leaves out unfinished ones', async () => {
    await render([DESTINATION, { ...DESTINATION, id: 'd2', label: 'New bot', is_active: false }]);
    const boxes = root.querySelectorAll<HTMLInputElement>('input[type=checkbox]');
    expect(boxes.length).toBe(1);
    expect(boxes[0].checked).toBe(true);
    expect(root.textContent).toContain('My Quiz Bot (Week 1 study group)');
  });

  it('says polls stay on the website when there is no bot', async () => {
    await render([]);
    expect(root.textContent).toContain('Only this website.');
    expect(root.querySelector('a')?.getAttribute('href')).toBe('/destinations');
  });

  it('submits the text to the ticked destinations and opens the job', async () => {
    await render();
    await type('Q1?');
    submitButton().click();
    const req = backend.expectOne({ method: 'POST', url: '/api/jobs/' });
    const form = req.request.body as FormData;
    expect(form.get('text')).toBe('Q1?');
    expect(form.getAll('destinations')).toEqual(['d1']);
    await fixture.whenStable();
    expect(submitButton().textContent?.trim()).toBe('Submitting...');
    req.flush({ ...JOB_DETAIL, id: 'new-job' });
    expect(router.navigateByUrl).toHaveBeenCalledWith('/jobs/new-job');
  });

  it('sends no destinations after unticking', async () => {
    await render();
    await type('Q1?');
    root.querySelector<HTMLInputElement>('input[type=checkbox]')!.click();
    await fixture.whenStable();
    submitButton().click();
    const req = backend.expectOne('/api/jobs/');
    expect((req.request.body as FormData).getAll('destinations')).toEqual([]);
    req.flush(JOB_DETAIL);
  });

  it('switches to a .txt upload', async () => {
    await render();
    button('Upload .txt').click();
    await fixture.whenStable();
    expect(root.querySelector('textarea')).toBeNull();
    expect(submitButton().disabled).toBe(true);

    const input = root.querySelector<HTMLInputElement>('input[type=file]')!;
    const file = new File(['Q1?'], 'questions.txt');
    Object.defineProperty(input, 'files', { value: [file] });
    input.dispatchEvent(new Event('change'));
    await fixture.whenStable();
    submitButton().click();

    const req = backend.expectOne('/api/jobs/');
    expect(((req.request.body as FormData).get('file') as File).name).toBe('questions.txt');
    req.flush(JOB_DETAIL);
  });

  it('shows the server error and lets you try again', async () => {
    await render();
    await type('nonsense');
    submitButton().click();
    backend
      .expectOne('/api/jobs/')
      .flush(
        { non_field_errors: ['Upload a quiz script first.'] },
        { status: 400, statusText: 'Bad Request' },
      );
    await fixture.whenStable();
    expect(root.textContent).toContain('Upload a quiz script first.');
    expect(submitButton().disabled).toBe(false);
    expect(router.navigateByUrl).not.toHaveBeenCalled();
  });
});

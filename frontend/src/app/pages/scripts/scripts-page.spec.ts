import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { ComponentFixture, TestBed } from '@angular/core/testing';

import { SCRIPT } from '../../../testing/fixtures';
import { ScriptsPage } from './scripts-page';

describe('ScriptsPage', () => {
  let backend: HttpTestingController;
  let fixture: ComponentFixture<ScriptsPage>;
  let root: HTMLElement;

  const OLD = { ...SCRIPT, id: 's0', version: 0, is_active: false, notes: '' };

  beforeEach(() => {
    document.cookie = 'csrftoken=t; path=/';
    TestBed.configureTestingModule({
      providers: [provideHttpClient(), provideHttpClientTesting()],
    });
    backend = TestBed.inject(HttpTestingController);
  });

  afterEach(() => backend.verify());

  async function render(list = [SCRIPT, OLD]) {
    fixture = TestBed.createComponent(ScriptsPage);
    root = fixture.nativeElement;
    backend.expectOne('/api/scripts/').flush(list);
    await fixture.whenStable();
  }

  const button = (label: string) =>
    [...root.querySelectorAll('button')].find((b) => b.textContent?.trim() === label);

  async function pickFile(name = 'quiz.py') {
    const input = root.querySelector<HTMLInputElement>('input[type=file]')!;
    Object.defineProperty(input, 'files', {
      value: [new File(['code'], name)],
      configurable: true,
    });
    input.dispatchEvent(new Event('change'));
    await fixture.whenStable();
    return input;
  }

  it('lists versions with the active badge and notes', async () => {
    await render();
    const items = root.querySelectorAll('li');
    expect(items[0].textContent).toContain('Version 1');
    expect(items[0].textContent).toContain('active');
    expect(items[0].textContent).toContain(' · first try');
    expect(items[0].textContent).not.toContain('Use this version');
    expect(items[1].textContent).toContain('Use this version');
  });

  it('shows the empty text', async () => {
    await render([]);
    expect(root.textContent).toContain('No script yet. Upload one to submit quiz jobs.');
  });

  it('keeps Upload off until a file is picked, then uploads and reloads', async () => {
    await render();
    expect(button('Upload')!.disabled).toBe(true);
    const input = await pickFile();
    const notes = root.querySelector<HTMLInputElement>('input[type=text]')!;
    notes.value = 'shorter explanations';
    notes.dispatchEvent(new Event('input'));
    await fixture.whenStable();

    button('Upload')!.click();
    const req = backend.expectOne({ method: 'POST', url: '/api/scripts/' });
    expect((req.request.body as FormData).get('notes')).toBe('shorter explanations');
    await fixture.whenStable();
    expect(button('Uploading...')).toBeDefined();
    req.flush({ ...SCRIPT, version: 2 });
    backend.expectOne('/api/scripts/').flush([SCRIPT]);
    await fixture.whenStable();

    expect(notes.value).toBe('');
    expect(input.value).toBe('');
    expect(button('Upload')!.disabled).toBe(true);
  });

  it('shows why an upload was refused', async () => {
    await render();
    await pickFile('quiz.txt');
    button('Upload')!.click();
    backend
      .expectOne('/api/scripts/')
      .flush(
        { file: ['The script needs a run(text, llm) function.'] },
        { status: 400, statusText: 'Bad Request' },
      );
    await fixture.whenStable();
    expect(root.textContent).toContain('The script needs a run(text, llm) function.');
  });

  it('shows and hides the code of a version', async () => {
    await render();
    button('View code')!.click();
    backend
      .expectOne('/api/scripts/s1/')
      .flush({ ...SCRIPT, code: 'def run(text, llm):\n    return []' });
    await fixture.whenStable();
    expect(root.querySelector('pre')?.textContent).toContain('def run(text, llm):');
    button('Hide code')!.click();
    await fixture.whenStable();
    expect(root.querySelector('pre')).toBeNull();
  });

  it('switches the active version', async () => {
    await render();
    button('Use this version')!.click();
    backend
      .expectOne({ method: 'POST', url: '/api/scripts/s0/activate/' })
      .flush({ ...OLD, is_active: true });
    backend.expectOne('/api/scripts/').flush([
      { ...SCRIPT, is_active: false },
      { ...OLD, is_active: true },
    ]);
    await fixture.whenStable();
    expect(root.querySelectorAll('li')[1].textContent).toContain('active');
  });
});

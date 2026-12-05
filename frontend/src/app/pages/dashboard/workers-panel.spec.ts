import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { ComponentFixture, TestBed } from '@angular/core/testing';

import { Worker } from '../../core/api/models';
import { WORKER } from '../../../testing/fixtures';
import { PAIRING_REFRESH_MS, REFRESH_MS, WorkersPanel } from './workers-panel';

describe('WorkersPanel', () => {
  let backend: HttpTestingController;
  let fixture: ComponentFixture<WorkersPanel>;
  let root: HTMLElement;

  beforeEach(() => {
    vi.useFakeTimers();
    document.cookie = 'csrftoken=t; path=/';
    TestBed.configureTestingModule({
      providers: [provideHttpClient(), provideHttpClientTesting()],
    });
    backend = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    fixture?.destroy();
    vi.useRealTimers();
    backend.verify();
  });

  async function render() {
    fixture = TestBed.createComponent(WorkersPanel);
    root = fixture.nativeElement;
    await settle();
  }

  async function settle() {
    await vi.advanceTimersByTimeAsync(0);
    await fixture.whenStable();
  }

  // Answers the open list request. A 5-second and a 3-second tick can
  // overlap; the panel then drops the older request, so only live ones count.
  function answerList(list: Worker[]) {
    const open = backend
      .match({ method: 'GET', url: '/api/workers/' })
      .filter((req) => !req.cancelled);
    expect(open.length).toBe(1);
    open[0].flush(list);
  }

  const button = (label: string) =>
    [...root.querySelectorAll('button')].find((b) => b.textContent?.trim() === label)!;

  it('shows Loading until the list arrives, then the empty text', async () => {
    await render();
    expect(root.textContent).toContain('Loading...');
    answerList([]);
    await settle();
    expect(root.textContent).toContain('No workers yet. Add one to run jobs on your PC.');
  });

  it('shows each worker with its OS, version, available models and status', async () => {
    await render();
    answerList([WORKER, { ...WORKER, id: 'w2', name: 'Old PC', status: 'revoked', models: [] }]);
    await settle();
    const items = root.querySelectorAll('li');
    expect(items[0].textContent).toContain('Test laptop');
    expect(items[0].textContent).toContain('windows, version 0.3.0');
    expect(items[0].textContent).toContain('Model: Qwen2.5 3B Instruct (llama.cpp)');
    expect(items[0].textContent).not.toContain('Old model');
    expect(items[0].querySelector('span')?.className).toContain('bg-green-100');
    expect(items[1].textContent).toContain('Model: none reported yet');
    expect(items[1].textContent).not.toContain('Revoke');
  });

  it('refreshes every 5 seconds', async () => {
    await render();
    answerList([]);
    await vi.advanceTimersByTimeAsync(REFRESH_MS);
    answerList([WORKER]);
    await settle();
    expect(root.textContent).toContain('Test laptop');
  });

  it('treats a failed list as empty', async () => {
    await render();
    backend.expectOne('/api/workers/').flush(null, { status: 500, statusText: 'Server Error' });
    await settle();
    expect(root.textContent).toContain('No workers yet.');
  });

  it('shows the pair command, checks every 3 seconds, and hides it when the PC appears', async () => {
    await render();
    answerList([]);
    await settle();

    button('Add a worker').click();
    backend
      .expectOne({ method: 'POST', url: '/api/workers/pairing-codes/' })
      .flush({ code: 'ABCD-EFGH', expires_at: '', server: 'https://api.example.com' });
    await settle();
    expect(root.querySelector('code')?.textContent).toBe(
      'aiplatform-worker pair --server https://api.example.com ABCD-EFGH',
    );
    expect(root.textContent).toContain('Waiting for your PC...');

    await vi.advanceTimersByTimeAsync(PAIRING_REFRESH_MS);
    answerList([]);
    await settle();
    expect(root.querySelector('code')).not.toBeNull();

    await vi.advanceTimersByTimeAsync(PAIRING_REFRESH_MS);
    answerList([WORKER]);
    await settle();
    expect(root.querySelector('code')).toBeNull();
    expect(root.textContent).toContain('Test laptop');
  });

  it('leaves out --server for a local server', async () => {
    await render();
    answerList([]);
    await settle();
    button('Add a worker').click();
    backend
      .expectOne('/api/workers/pairing-codes/')
      .flush({ code: 'ABCD-EFGH', expires_at: '', server: null });
    await settle();
    expect(root.querySelector('code')?.textContent).toBe('aiplatform-worker pair ABCD-EFGH');
  });

  it('revokes a worker and reloads the list', async () => {
    await render();
    answerList([WORKER]);
    await settle();
    button('Revoke').click();
    backend
      .expectOne({ method: 'POST', url: '/api/workers/w1/revoke/' })
      .flush({ ...WORKER, status: 'revoked' });
    answerList([{ ...WORKER, status: 'revoked' }]);
    await settle();
    expect(root.textContent).toContain('revoked');
    expect(button('Revoke')).toBeUndefined();
  });
});

import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';

import { ApiStatus } from './api-status';

describe('ApiStatus', () => {
  let backend: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [provideHttpClient(), provideHttpClientTesting()],
    });
    backend = TestBed.inject(HttpTestingController);
  });

  async function render(answer: (req: ReturnType<typeof backend.expectOne>) => void) {
    const fixture = TestBed.createComponent(ApiStatus);
    await fixture.whenStable();
    const root = fixture.nativeElement as HTMLElement;
    expect(root.textContent).toContain('Checking the API...');
    answer(backend.expectOne('/api/health/'));
    await fixture.whenStable();
    return root.textContent;
  }

  it('says the API is up', async () => {
    expect(await render((req) => req.flush({ status: 'ok' }))).toContain('API is up');
  });

  it('says the API is down when Django does not answer', async () => {
    expect(await render((req) => req.error(new ProgressEvent('error')))).toContain(
      'API is not reachable',
    );
  });
});

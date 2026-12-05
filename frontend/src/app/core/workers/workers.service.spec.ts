import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';

import { WORKER } from '../../../testing/fixtures';
import { WorkersService } from './workers.service';

describe('WorkersService', () => {
  let service: WorkersService;
  let backend: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [provideHttpClient(), provideHttpClientTesting()],
    });
    service = TestBed.inject(WorkersService);
    backend = TestBed.inject(HttpTestingController);
  });

  afterEach(() => backend.verify());

  it('lists workers', () => {
    let result: unknown;
    service.list().subscribe((list) => (result = list));
    backend.expectOne({ method: 'GET', url: '/api/workers/' }).flush([WORKER]);
    expect(result).toEqual([WORKER]);
  });

  it('asks for a pairing code', () => {
    service.newCode().subscribe();
    backend
      .expectOne({ method: 'POST', url: '/api/workers/pairing-codes/' })
      .flush({ code: 'ABCD-EFGH', expires_at: '', server: null });
  });

  it('revokes a worker', () => {
    service.revoke('w1').subscribe();
    backend.expectOne({ method: 'POST', url: '/api/workers/w1/revoke/' }).flush(WORKER);
  });
});

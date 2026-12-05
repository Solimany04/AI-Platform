import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';

import { API_KEY } from '../../../testing/fixtures';
import { ApiKeysService } from './api-keys.service';

describe('ApiKeysService', () => {
  let service: ApiKeysService;
  let backend: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [provideHttpClient(), provideHttpClientTesting()],
    });
    service = TestBed.inject(ApiKeysService);
    backend = TestBed.inject(HttpTestingController);
  });

  afterEach(() => backend.verify());

  it('lists, creates and revokes keys', () => {
    service.list().subscribe();
    backend.expectOne({ method: 'GET', url: '/api/api-keys/' }).flush([API_KEY]);

    service.create('my app').subscribe();
    const req = backend.expectOne({ method: 'POST', url: '/api/api-keys/' });
    expect(req.request.body).toEqual({ name: 'my app' });
    req.flush({ ...API_KEY, key: 'aip_full' });

    service.revoke('k1').subscribe();
    backend.expectOne({ method: 'POST', url: '/api/api-keys/k1/revoke/' }).flush(API_KEY);
  });
});

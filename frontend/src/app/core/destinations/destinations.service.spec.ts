import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';

import { DELIVERY, DESTINATION } from '../../../testing/fixtures';
import { DestinationsService } from './destinations.service';

describe('DestinationsService', () => {
  let service: DestinationsService;
  let backend: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [provideHttpClient(), provideHttpClientTesting()],
    });
    service = TestBed.inject(DestinationsService);
    backend = TestBed.inject(HttpTestingController);
  });

  afterEach(() => backend.verify());

  it('lists destinations', () => {
    service.list().subscribe();
    backend.expectOne({ method: 'GET', url: '/api/destinations/' }).flush([DESTINATION]);
  });

  it('retries a failed delivery', () => {
    service.retryDelivery('dl1').subscribe();
    backend.expectOne({ method: 'POST', url: '/api/deliveries/dl1/retry/' }).flush(DELIVERY);
  });
});

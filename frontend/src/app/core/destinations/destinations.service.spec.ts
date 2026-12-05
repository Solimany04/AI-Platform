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

describe('DestinationsService (managing bots)', () => {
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

  it('connects a bot with its token and name', () => {
    service.addTelegram('123:AA', 'Study bot').subscribe();
    const req = backend.expectOne({ method: 'POST', url: '/api/destinations/telegram/' });
    expect(req.request.body).toEqual({ token: '123:AA', label: 'Study bot' });
    req.flush(DESTINATION);
  });

  it('finds chats and chooses one', () => {
    service.chats('d1').subscribe();
    backend
      .expectOne({ method: 'GET', url: '/api/destinations/d1/chats/' })
      .flush([{ id: -100, type: 'group', title: 'Study group' }]);
    service.chooseChat('d1', -100).subscribe();
    const req = backend.expectOne({ method: 'POST', url: '/api/destinations/d1/chat/' });
    expect(req.request.body).toEqual({ chat_id: -100 });
    req.flush(DESTINATION);
  });

  it('removes a bot', () => {
    service.remove('d1').subscribe();
    backend
      .expectOne({ method: 'DELETE', url: '/api/destinations/d1/' })
      .flush(null, { status: 204, statusText: 'No Content' });
  });
});

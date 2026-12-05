import { HttpClient } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';

import { Delivery, Destination } from '../api/models';

/** Where quiz polls go besides the website: the user's Telegram bots. */
@Injectable({ providedIn: 'root' })
export class DestinationsService {
  private readonly http = inject(HttpClient);

  list(): Observable<Destination[]> {
    return this.http.get<Destination[]>('/api/destinations/');
  }

  retryDelivery(id: string): Observable<Delivery> {
    return this.http.post<Delivery>(`/api/deliveries/${id}/retry/`, null);
  }
}

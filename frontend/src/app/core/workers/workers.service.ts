import { HttpClient } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';

import { PairingCode, Worker } from '../api/models';

/** The user's PCs (workers) and the one-time codes that pair a new one (M2). */
@Injectable({ providedIn: 'root' })
export class WorkersService {
  private readonly http = inject(HttpClient);

  list(): Observable<Worker[]> {
    return this.http.get<Worker[]>('/api/workers/');
  }

  newCode(): Observable<PairingCode> {
    return this.http.post<PairingCode>('/api/workers/pairing-codes/', null);
  }

  revoke(id: string): Observable<Worker> {
    return this.http.post<Worker>(`/api/workers/${id}/revoke/`, null);
  }
}

import { HttpClient } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';

import { ApiKey } from '../api/models';

/**
 * Keys for the public API at /api/v1/ (D-29). Managed with the session
 * cookie only, so a leaked key cannot make more keys.
 */
@Injectable({ providedIn: 'root' })
export class ApiKeysService {
  private readonly http = inject(HttpClient);

  list(): Observable<ApiKey[]> {
    return this.http.get<ApiKey[]>('/api/api-keys/');
  }

  /** The answer carries the full key once; the server keeps only a hash. */
  create(name: string): Observable<ApiKey> {
    return this.http.post<ApiKey>('/api/api-keys/', { name });
  }

  revoke(id: string): Observable<ApiKey> {
    return this.http.post<ApiKey>(`/api/api-keys/${id}/revoke/`, null);
  }
}

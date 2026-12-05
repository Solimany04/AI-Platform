import { HttpClient } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';

import { Script } from '../api/models';

/** The user's quiz script versions; the active one runs on their PC. */
@Injectable({ providedIn: 'root' })
export class ScriptsService {
  private readonly http = inject(HttpClient);

  list(): Observable<Script[]> {
    return this.http.get<Script[]>('/api/scripts/');
  }

  /** One version with its source code. */
  get(id: string): Observable<Script> {
    return this.http.get<Script>(`/api/scripts/${id}/`);
  }

  upload(file: File, notes: string): Observable<Script> {
    const form = new FormData();
    form.append('task_type', 'quiz');
    form.append('file', file);
    form.append('notes', notes);
    return this.http.post<Script>('/api/scripts/', form);
  }

  activate(id: string): Observable<Script> {
    return this.http.post<Script>(`/api/scripts/${id}/activate/`, null);
  }
}

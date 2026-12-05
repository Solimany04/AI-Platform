import { HttpClient } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';

import { Job, JobDetail } from '../api/models';

/** Questions come either as pasted text or as a .txt file. */
export type QuizInput = { text: string } | { file: File };

/** Quiz jobs: submit, list, follow one, cancel (M3). */
@Injectable({ providedIn: 'root' })
export class JobsService {
  private readonly http = inject(HttpClient);

  list(): Observable<Job[]> {
    return this.http.get<Job[]>('/api/jobs/');
  }

  get(id: string): Observable<JobDetail> {
    return this.http.get<JobDetail>(`/api/jobs/${id}/`);
  }

  /** Sends a multipart form, the same fields the Django serializer reads. */
  submitQuiz(input: QuizInput, destinationIds: string[] = []): Observable<JobDetail> {
    const form = new FormData();
    form.append('task_type', 'quiz');
    if ('file' in input) form.append('file', input.file);
    else form.append('text', input.text);
    destinationIds.forEach((id) => form.append('destinations', id));
    return this.http.post<JobDetail>('/api/jobs/', form);
  }

  cancel(id: string): Observable<JobDetail> {
    return this.http.post<JobDetail>(`/api/jobs/${id}/cancel/`, null);
  }
}

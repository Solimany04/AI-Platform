import { HttpClient } from '@angular/common/http';
import { Injectable, inject, signal } from '@angular/core';
import { Observable, tap } from 'rxjs';

import { User } from '../api/models';

/**
 * Log in, sign up and log out with Django's session cookie (D-17).
 * `user` holds whoever is logged in, or null before the first check.
 */
@Injectable({ providedIn: 'root' })
export class AuthService {
  private readonly http = inject(HttpClient);
  private readonly current = signal<User | null>(null);

  readonly user = this.current.asReadonly();

  me(): Observable<User> {
    return this.http.get<User>('/api/auth/me/').pipe(tap((user) => this.current.set(user)));
  }

  login(email: string, password: string): Observable<User> {
    return this.http
      .post<User>('/api/auth/login/', { email, password })
      .pipe(tap((user) => this.current.set(user)));
  }

  signup(email: string, password: string): Observable<User> {
    return this.http
      .post<User>('/api/auth/signup/', { email, password })
      .pipe(tap((user) => this.current.set(user)));
  }

  logout(): Observable<void> {
    return this.http.post<void>('/api/auth/logout/', null).pipe(tap(() => this.current.set(null)));
  }
}

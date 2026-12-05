import { inject } from '@angular/core';
import { CanActivateChildFn, Router } from '@angular/router';
import { catchError, map, of } from 'rxjs';

import { AuthService } from './auth.service';

/**
 * Guards the private pages. Asks Django who is logged in on every
 * navigation (as the Next.js page shell did), so an expired session sends
 * the visitor to the login page instead of showing empty lists.
 */
export const authGuard: CanActivateChildFn = () => {
  const auth = inject(AuthService);
  const router = inject(Router);
  return auth.me().pipe(
    map(() => true),
    catchError(() => of(router.parseUrl('/login'))),
  );
};

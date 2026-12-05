import { Component, inject } from '@angular/core';
import { toSignal } from '@angular/core/rxjs-interop';
import { NavigationEnd, Router, RouterLink, RouterOutlet } from '@angular/router';
import { filter, map } from 'rxjs';

import { AuthService } from '../core/auth/auth.service';

export const NAV_LINKS = [
  { href: '/dashboard', label: 'Dashboard' },
  { href: '/scripts', label: 'Scripts' },
  { href: '/jobs', label: 'Jobs' },
  { href: '/destinations', label: 'Destinations' },
  { href: '/api-keys', label: 'API keys' },
];

/**
 * Shared frame for the private pages: the nav bar, the log out button and
 * the demo banner. The login check itself is authGuard, on the route.
 */
@Component({
  selector: 'app-shell',
  imports: [RouterLink, RouterOutlet],
  templateUrl: './shell.html',
})
export class Shell {
  private readonly auth = inject(AuthService);
  private readonly router = inject(Router);

  protected readonly links = NAV_LINKS;
  protected readonly user = this.auth.user;
  protected readonly path = toSignal(
    this.router.events.pipe(
      filter((e) => e instanceof NavigationEnd),
      map(() => this.router.url),
    ),
    { initialValue: this.router.url },
  );

  protected logout(): void {
    this.auth.logout().subscribe({
      next: () => this.router.navigateByUrl('/login'),
    });
  }
}

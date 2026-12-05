import { Component, inject } from '@angular/core';

import { AuthService } from '../../core/auth/auth.service';
import { WorkersPanel } from './workers-panel';

@Component({
  selector: 'app-dashboard-page',
  imports: [WorkersPanel],
  template: `
    <h1 class="mt-8 text-2xl font-semibold tracking-tight">Dashboard</h1>
    <p class="mt-4 text-neutral-600 dark:text-neutral-400">
      Signed in as
      <span class="font-medium text-neutral-900 dark:text-neutral-100">{{ user()?.email }}</span>.
    </p>
    <app-workers-panel />
  `,
})
export class DashboardPage {
  protected readonly user = inject(AuthService).user;
}

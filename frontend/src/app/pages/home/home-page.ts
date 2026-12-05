import { Component } from '@angular/core';
import { RouterLink } from '@angular/router';

import { ApiStatus } from './api-status';

@Component({
  selector: 'app-home-page',
  imports: [RouterLink, ApiStatus],
  template: `
    <main class="mx-auto max-w-2xl px-4 py-16">
      <h1 class="text-3xl font-semibold tracking-tight">AI Platform</h1>
      <p class="mt-2 text-neutral-600 dark:text-neutral-400">
        Automation on your phone, powered by your own computer.
      </p>
      <div class="mt-8 flex gap-3">
        <a
          routerLink="/signup"
          class="rounded-md bg-neutral-900 px-4 py-2 font-medium text-white dark:bg-neutral-100 dark:text-neutral-900"
          >Sign up</a
        >
        <a
          routerLink="/login"
          class="rounded-md border border-neutral-300 px-4 py-2 font-medium dark:border-neutral-700"
          >Log in</a
        >
      </div>
      <app-api-status />
    </main>
  `,
})
export class HomePage {}

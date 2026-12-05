import { Routes } from '@angular/router';

import { authGuard } from './core/auth/auth.guard';

// The same URLs as the Next.js website. Every page is its own lazy chunk;
// the private ones sit inside the shell (nav bar, demo banner) and behind
// the login check.
export const routes: Routes = [
  {
    path: '',
    pathMatch: 'full',
    loadComponent: () => import('./pages/home/home-page').then((m) => m.HomePage),
  },
  {
    path: 'login',
    loadComponent: () => import('./pages/auth/login-page').then((m) => m.LoginPage),
  },
  {
    path: 'signup',
    loadComponent: () => import('./pages/auth/signup-page').then((m) => m.SignupPage),
  },
  {
    path: '',
    loadComponent: () => import('./layout/shell').then((m) => m.Shell),
    canActivateChild: [authGuard],
    children: [
      {
        path: 'dashboard',
        loadComponent: () =>
          import('./pages/dashboard/dashboard-page').then((m) => m.DashboardPage),
      },
      {
        path: 'jobs',
        loadComponent: () => import('./pages/jobs/jobs-page').then((m) => m.JobsPage),
      },
      {
        path: 'jobs/:id',
        loadComponent: () => import('./pages/jobs/job-page').then((m) => m.JobPage),
      },
      {
        path: 'scripts',
        loadComponent: () => import('./pages/scripts/scripts-page').then((m) => m.ScriptsPage),
      },
      {
        path: 'destinations',
        loadComponent: () =>
          import('./pages/destinations/destinations-page').then((m) => m.DestinationsPage),
      },
      {
        path: 'api-keys',
        loadComponent: () => import('./pages/api-keys/api-keys-page').then((m) => m.ApiKeysPage),
      },
    ],
  },
  { path: '**', redirectTo: '' },
];

import { provideHttpClient, withInterceptors, withNoXsrfProtection } from '@angular/common/http';
import { ApplicationConfig, provideBrowserGlobalErrorListeners } from '@angular/core';
import { provideRouter, withComponentInputBinding } from '@angular/router';

import { routes } from './app.routes';
import { csrfInterceptor } from './core/api/csrf.interceptor';

export const appConfig: ApplicationConfig = {
  providers: [
    provideBrowserGlobalErrorListeners(),
    // Route parameters such as /jobs/:id arrive as component inputs.
    provideRouter(routes, withComponentInputBinding()),
    // Angular's own XSRF support uses other cookie and header names than
    // Django, so csrfInterceptor does that job instead.
    provideHttpClient(withInterceptors([csrfInterceptor]), withNoXsrfProtection()),
  ],
};

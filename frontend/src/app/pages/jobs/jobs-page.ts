import { Component } from '@angular/core';

import { JobList } from './job-list';
import { NewQuizForm } from './new-quiz-form';

@Component({
  selector: 'app-jobs-page',
  imports: [NewQuizForm, JobList],
  template: `
    <h1 class="mt-8 text-2xl font-semibold tracking-tight">Jobs</h1>
    <app-new-quiz-form />
    <app-job-list />
  `,
})
export class JobsPage {}

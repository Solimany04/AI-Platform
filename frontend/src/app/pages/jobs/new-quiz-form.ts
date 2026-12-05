import { Component, computed, inject, signal } from '@angular/core';
import { toSignal } from '@angular/core/rxjs-interop';
import { NonNullableFormBuilder, ReactiveFormsModule } from '@angular/forms';
import { Router, RouterLink } from '@angular/router';

import { errorText } from '../../core/api/api-error';
import { Destination } from '../../core/api/models';
import { DestinationsService } from '../../core/destinations/destinations.service';
import { JobsService } from '../../core/jobs/jobs.service';
import { buttonPrimary, card, errorBox } from '../../shared/ui';

export const QUIZ_PLACEHOLDER = `What is the capital of Egypt?
A) Alexandria
B) Cairo
Answer: B

Which planet is the Red Planet?
1- Venus
2- Mars
Answer: Mars`;

/** Submits a quiz job from pasted text or a .txt file, then opens it. */
@Component({
  selector: 'app-new-quiz-form',
  imports: [ReactiveFormsModule, RouterLink],
  templateUrl: './new-quiz-form.html',
})
export class NewQuizForm {
  private readonly jobs = inject(JobsService);
  private readonly router = inject(Router);

  protected readonly form = inject(NonNullableFormBuilder).group({ text: '' });
  private readonly text = toSignal(this.form.controls.text.valueChanges, { initialValue: '' });

  protected readonly mode = signal<'text' | 'file'>('text');
  protected readonly file = signal<File | null>(null);
  protected readonly error = signal('');
  protected readonly busy = signal(false);
  protected readonly targets = signal<Destination[]>([]);
  protected readonly chosen = signal<ReadonlySet<string>>(new Set());

  protected readonly ready = computed(() =>
    this.mode() === 'text' ? this.text().trim().length > 0 : this.file() !== null,
  );

  protected readonly placeholder = QUIZ_PLACEHOLDER;
  protected readonly card = card;
  protected readonly buttonPrimary = buttonPrimary;
  protected readonly errorBox = errorBox;

  constructor() {
    // Active destinations, all ticked by default.
    inject(DestinationsService)
      .list()
      .subscribe({
        next: (list) => {
          const active = list.filter((d) => d.is_active);
          this.targets.set(active);
          this.chosen.set(new Set(active.map((d) => d.id)));
        },
        error: () => this.targets.set([]),
      });
  }

  protected tabClass(active: boolean): string {
    return `rounded-md px-3 py-1 text-sm ${active ? 'bg-neutral-200 font-medium dark:bg-neutral-800' : 'text-neutral-500'}`;
  }

  protected pickFile(event: Event): void {
    this.file.set((event.target as HTMLInputElement).files?.[0] ?? null);
  }

  protected toggle(id: string): void {
    const next = new Set(this.chosen());
    if (next.has(id)) next.delete(id);
    else next.add(id);
    this.chosen.set(next);
  }

  protected submit(): void {
    const file = this.file();
    const input = this.mode() === 'file' && file ? { file } : { text: this.text() };
    this.busy.set(true);
    this.error.set('');
    this.jobs.submitQuiz(input, [...this.chosen()]).subscribe({
      next: (job) => this.router.navigateByUrl(`/jobs/${job.id}`),
      error: (err: unknown) => {
        this.error.set(errorText(err));
        this.busy.set(false);
      },
    });
  }
}

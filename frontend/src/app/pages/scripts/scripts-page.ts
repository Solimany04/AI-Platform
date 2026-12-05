import { Component, ElementRef, inject, signal, viewChild } from '@angular/core';
import { NonNullableFormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';

import { errorText } from '../../core/api/api-error';
import { Script } from '../../core/api/models';
import { ScriptsService } from '../../core/scripts/scripts.service';
import { LocalTimePipe } from '../../shared/local-time.pipe';
import { buttonPrimary, buttonSecondary, card, errorBox } from '../../shared/ui';

export const SAMPLE_SCRIPT_URL =
  'https://github.com/Solimany04/AI-Platform/blob/main/examples/quiz_script.py';

/** Upload quiz script versions, read their code, pick the one that runs. */
@Component({
  selector: 'app-scripts-page',
  imports: [ReactiveFormsModule, LocalTimePipe],
  templateUrl: './scripts-page.html',
})
export class ScriptsPage {
  private readonly scripts = inject(ScriptsService);
  private readonly fileInput = viewChild.required<ElementRef<HTMLInputElement>>('fileInput');

  protected readonly form = inject(NonNullableFormBuilder).group({
    notes: ['', Validators.maxLength(200)],
  });
  protected readonly list = signal<Script[] | null>(null);
  protected readonly file = signal<File | null>(null);
  protected readonly error = signal('');
  protected readonly busy = signal(false);
  /** The version whose code is shown, with its code. */
  protected readonly openCode = signal<Script | null>(null);

  protected readonly sampleUrl = SAMPLE_SCRIPT_URL;
  protected readonly card = card;
  protected readonly buttonPrimary = buttonPrimary;
  protected readonly buttonSecondary = buttonSecondary;
  protected readonly errorBox = errorBox;

  constructor() {
    this.refresh();
  }

  protected refresh(): void {
    this.scripts.list().subscribe({
      next: (list) => this.list.set(list),
      error: () => this.list.set([]),
    });
  }

  protected pickFile(event: Event): void {
    this.file.set((event.target as HTMLInputElement).files?.[0] ?? null);
  }

  protected upload(): void {
    const file = this.file();
    if (!file) return;
    this.busy.set(true);
    this.error.set('');
    this.scripts.upload(file, this.form.controls.notes.value).subscribe({
      next: () => {
        this.file.set(null);
        this.form.reset();
        this.fileInput().nativeElement.value = '';
        this.busy.set(false);
        this.refresh();
      },
      error: (err: unknown) => {
        this.error.set(errorText(err));
        this.busy.set(false);
      },
    });
  }

  protected toggleCode(script: Script): void {
    if (this.openCode()?.id === script.id) {
      this.openCode.set(null);
      return;
    }
    this.scripts.get(script.id).subscribe((full) => this.openCode.set(full));
  }

  protected activate(script: Script): void {
    this.scripts.activate(script.id).subscribe(() => this.refresh());
  }
}

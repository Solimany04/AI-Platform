import { Component, computed, input } from '@angular/core';

/** One line of red error text under a form field; nothing when there is no error. */
@Component({
  selector: 'app-field-error',
  template: `
    @if (text()) {
      <span class="mt-1 block text-sm font-normal text-red-700 dark:text-red-400">{{
        text()
      }}</span>
    }
  `,
})
export class FieldError {
  readonly messages = input<string[] | string | undefined>();

  protected readonly text = computed(() => {
    const messages = this.messages();
    if (!messages) return '';
    return (Array.isArray(messages) ? messages : [messages]).join(' ');
  });
}

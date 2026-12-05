import { TestBed } from '@angular/core/testing';

import { FieldError } from './field-error';

describe('FieldError', () => {
  async function render(messages: string[] | string | undefined) {
    const fixture = TestBed.createComponent(FieldError);
    fixture.componentRef.setInput('messages', messages);
    await fixture.whenStable();
    return fixture.nativeElement as HTMLElement;
  }

  it('renders nothing without messages', async () => {
    expect((await render(undefined)).textContent?.trim()).toBe('');
  });

  it('joins a list of messages', async () => {
    expect((await render(['Too short.', 'Too common.'])).textContent?.trim()).toBe(
      'Too short. Too common.',
    );
  });

  it('accepts a single message', async () => {
    expect((await render('Wrong password.')).textContent?.trim()).toBe('Wrong password.');
  });
});

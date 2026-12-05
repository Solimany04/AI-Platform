import { Component, computed, inject, input, output, signal } from '@angular/core';

import { errorText } from '../../core/api/api-error';
import { Destination, TelegramChat } from '../../core/api/models';
import { DestinationsService } from '../../core/destinations/destinations.service';
import { buttonSecondary, errorBox } from '../../shared/ui';

/** Finishing a bot: the user writes to it, then picks the chat it saw. */
@Component({
  selector: 'app-choose-chat',
  templateUrl: './choose-chat.html',
})
export class ChooseChat {
  private readonly destinations = inject(DestinationsService);

  readonly destination = input.required<Destination>();
  /** Fires once a chat is chosen, so the list can reload. */
  readonly done = output<void>();

  protected readonly chats = signal<TelegramChat[] | null>(null);
  protected readonly error = signal('');
  protected readonly busy = signal(false);
  protected readonly botLink = computed(() => `https://t.me/${this.destination().bot_username}`);

  protected readonly buttonSecondary = buttonSecondary;
  protected readonly errorBox = errorBox;

  protected look(): void {
    this.busy.set(true);
    this.error.set('');
    this.destinations.chats(this.destination().id).subscribe({
      next: (chats) => {
        this.chats.set(chats);
        this.busy.set(false);
      },
      error: (err: unknown) => {
        this.error.set(errorText(err));
        this.busy.set(false);
      },
    });
  }

  protected choose(chat: TelegramChat): void {
    this.busy.set(true);
    this.error.set('');
    this.destinations.chooseChat(this.destination().id, chat.id).subscribe({
      next: () => this.done.emit(),
      error: (err: unknown) => {
        this.error.set(errorText(err));
        this.busy.set(false);
      },
    });
  }
}

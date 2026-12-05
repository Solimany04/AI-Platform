import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { ComponentFixture, TestBed } from '@angular/core/testing';

import { DESTINATION } from '../../../testing/fixtures';
import { DestinationsPage } from './destinations-page';

describe('DestinationsPage', () => {
  let backend: HttpTestingController;
  let fixture: ComponentFixture<DestinationsPage>;
  let root: HTMLElement;

  const NEW_BOT = {
    ...DESTINATION,
    id: 'd2',
    label: 'New bot',
    bot_username: 'new_bot',
    chat_title: '',
    chat_type: '',
    is_active: false,
  };

  beforeEach(() => {
    document.cookie = 'csrftoken=t; path=/';
    TestBed.configureTestingModule({
      providers: [provideHttpClient(), provideHttpClientTesting()],
    });
    backend = TestBed.inject(HttpTestingController);
  });

  afterEach(() => backend.verify());

  async function render(list = [DESTINATION, NEW_BOT]) {
    fixture = TestBed.createComponent(DestinationsPage);
    root = fixture.nativeElement;
    backend.expectOne('/api/destinations/').flush(list);
    await fixture.whenStable();
  }

  const button = (label: string, within: ParentNode = root) =>
    [...within.querySelectorAll('button')].find((b) => b.textContent?.trim() === label);

  async function fill(label: string, value: string) {
    const input = root.querySelector<HTMLInputElement>(`input[aria-label="${label}"]`)!;
    input.value = value;
    input.dispatchEvent(new Event('input'));
    await fixture.whenStable();
  }

  it('lists a ready bot with its chat, and a new one with the steps to pick a chat', async () => {
    await render();
    const [ready, pending] = root.querySelectorAll(':scope > ul > li');
    expect(ready.textContent).toContain('ready');
    expect(ready.textContent).toContain('@my_quiz_bot → Week 1 study group (group)');
    expect(ready.querySelector('app-choose-chat')).toBeNull();
    expect(pending.textContent).toContain('pick a chat');
    expect(pending.querySelector('a')?.getAttribute('href')).toBe('https://t.me/new_bot');
  });

  it('shows None yet', async () => {
    await render([]);
    expect(root.textContent).toContain('None yet.');
  });

  it('connects a bot with the trimmed token and clears the form', async () => {
    await render([]);
    expect(button('Connect')!.disabled).toBe(true);
    await fill('Bot token', '  123:AA  ');
    await fill('Name', 'Study bot');
    button('Connect')!.click();
    const req = backend.expectOne({ method: 'POST', url: '/api/destinations/telegram/' });
    expect(req.request.body).toEqual({ token: '123:AA', label: 'Study bot' });
    await fixture.whenStable();
    expect(button('Checking...')).toBeDefined();
    req.flush(NEW_BOT);
    backend.expectOne('/api/destinations/').flush([NEW_BOT]);
    await fixture.whenStable();
    expect(root.querySelector<HTMLInputElement>('input[aria-label="Bot token"]')!.value).toBe('');
    expect(root.textContent).toContain('New bot');
  });

  it('shows a refused token', async () => {
    await render([]);
    await fill('Bot token', 'bad');
    button('Connect')!.click();
    backend
      .expectOne('/api/destinations/telegram/')
      .flush(
        { token: ['Telegram did not accept this token.'] },
        { status: 400, statusText: 'Bad' },
      );
    await fixture.whenStable();
    expect(root.textContent).toContain('Telegram did not accept this token.');
  });

  it('removes a bot', async () => {
    await render();
    button('Remove')!.click();
    backend
      .expectOne({ method: 'DELETE', url: '/api/destinations/d1/' })
      .flush(null, { status: 204, statusText: 'No Content' });
    backend.expectOne('/api/destinations/').flush([NEW_BOT]);
    await fixture.whenStable();
    expect(root.textContent).not.toContain('My Quiz Bot');
  });

  it('finds chats, picks one and reloads the list', async () => {
    await render([NEW_BOT]);
    button('Find my chats')!.click();
    await fixture.whenStable();
    expect(button('Looking...')).toBeDefined();
    backend.expectOne('/api/destinations/d2/chats/').flush([]);
    await fixture.whenStable();
    expect(root.textContent).toContain('No chats yet. Write to the bot first, then look again.');

    button('Find my chats')!.click();
    backend
      .expectOne('/api/destinations/d2/chats/')
      .flush([{ id: -100, type: 'supergroup', title: 'Study group' }]);
    await fixture.whenStable();
    expect(root.textContent).toContain('Study group (supergroup)');

    button('Use this chat')!.click();
    const req = backend.expectOne({ method: 'POST', url: '/api/destinations/d2/chat/' });
    expect(req.request.body).toEqual({ chat_id: -100 });
    req.flush({ ...NEW_BOT, is_active: true, chat_title: 'Study group', chat_type: 'supergroup' });
    backend
      .expectOne('/api/destinations/')
      .flush([{ ...NEW_BOT, is_active: true, chat_title: 'Study group', chat_type: 'supergroup' }]);
    await fixture.whenStable();
    expect(root.textContent).toContain('@new_bot → Study group (supergroup)');
  });

  it('shows an error from Telegram while looking for chats', async () => {
    await render([NEW_BOT]);
    button('Find my chats')!.click();
    backend
      .expectOne('/api/destinations/d2/chats/')
      .flush({ detail: 'Telegram is not reachable.' }, { status: 502, statusText: 'Bad Gateway' });
    await fixture.whenStable();
    expect(root.textContent).toContain('Telegram is not reachable.');
    expect(button('Find my chats')!.disabled).toBe(false);
  });
});

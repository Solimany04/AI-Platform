import { HttpClient } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';

import { Delivery, Destination, TelegramChat } from '../api/models';

/** Where quiz polls go besides the website: the user's Telegram bots. */
@Injectable({ providedIn: 'root' })
export class DestinationsService {
  private readonly http = inject(HttpClient);

  list(): Observable<Destination[]> {
    return this.http.get<Destination[]>('/api/destinations/');
  }

  /** Checks the bot token with Telegram and stores it encrypted. */
  addTelegram(token: string, label: string): Observable<Destination> {
    return this.http.post<Destination>('/api/destinations/telegram/', { token, label });
  }

  /** Chats the bot has seen, to pick where polls go. */
  chats(id: string): Observable<TelegramChat[]> {
    return this.http.get<TelegramChat[]>(`/api/destinations/${id}/chats/`);
  }

  chooseChat(id: string, chatId: number): Observable<Destination> {
    return this.http.post<Destination>(`/api/destinations/${id}/chat/`, { chat_id: chatId });
  }

  remove(id: string): Observable<void> {
    return this.http.delete<void>(`/api/destinations/${id}/`);
  }

  retryDelivery(id: string): Observable<Delivery> {
    return this.http.post<Delivery>(`/api/deliveries/${id}/retry/`, null);
  }
}

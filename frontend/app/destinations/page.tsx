"use client";

import { FormEvent, useCallback, useEffect, useState } from "react";

import PageShell from "@/components/page-shell";
import { buttonPrimary, buttonSecondary, card, errorBox } from "@/components/ui";
import { Destination, destinations as destinationsApi, errorText, TelegramChat } from "@/lib/api";

// Finishing a bot: the user writes to it, then picks the chat it saw.
function ChooseChat({ destination, onDone }: { destination: Destination; onDone: () => void }) {
  const [chats, setChats] = useState<TelegramChat[] | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function look() {
    setBusy(true);
    setError("");
    try {
      setChats(await destinationsApi.chats(destination.id));
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  async function choose(chat: TelegramChat) {
    setBusy(true);
    setError("");
    try {
      await destinationsApi.chooseChat(destination.id, chat.id);
      onDone();
    } catch (err) {
      setError(errorText(err));
      setBusy(false);
    }
  }

  const botLink = `https://t.me/${destination.bot_username}`;
  return (
    <div className="mt-3 space-y-3 text-sm">
      <ol className="list-decimal space-y-1 pl-5 text-neutral-600 dark:text-neutral-400">
        <li>
          Open{" "}
          <a href={botLink} target="_blank" rel="noreferrer" className="underline">
            @{destination.bot_username}
          </a>{" "}
          and press Start, or add the bot to your group or channel (as an admin in a channel) and send a message
          there.
        </li>
        <li>Then look for the chat below and pick it. The bot sends a test message to that chat.</li>
      </ol>
      <p className="text-neutral-600 dark:text-neutral-400">
        Anyone can also send the bot <code>/quiz</code> with questions, or a .txt file. The quiz runs on your PC and
        the polls go back to that chat.
      </p>
      <button onClick={look} disabled={busy} className={buttonSecondary}>
        {busy && chats === null ? "Looking..." : "Find my chats"}
      </button>
      {chats !== null &&
        (chats.length === 0 ? (
          <p className="text-neutral-500">No chats yet. Write to the bot first, then look again.</p>
        ) : (
          <ul className="space-y-2">
            {chats.map((chat) => (
              <li key={chat.id} className="flex items-center justify-between gap-3">
                <span>
                  {chat.title} <span className="text-neutral-500">({chat.type})</span>
                </span>
                <button onClick={() => choose(chat)} disabled={busy} className={buttonSecondary}>
                  Use this chat
                </button>
              </li>
            ))}
          </ul>
        ))}
      {error && <p className={errorBox}>{error}</p>}
    </div>
  );
}

function DestinationsPanel() {
  const [list, setList] = useState<Destination[] | null>(null);
  const [token, setToken] = useState("");
  const [label, setLabel] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const refresh = useCallback(() => {
    destinationsApi.list().then(setList).catch(() => setList([]));
  }, []);
  useEffect(refresh, [refresh]);

  async function handleAdd(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      await destinationsApi.addTelegram(token.trim(), label);
      setToken("");
      setLabel("");
      refresh();
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  async function handleRemove(destination: Destination) {
    await destinationsApi.remove(destination.id);
    refresh();
  }

  const input =
    "w-full rounded-md border border-neutral-300 bg-transparent px-3 py-1.5 text-sm dark:border-neutral-700";

  return (
    <>
      <p className="mt-4 text-neutral-600 dark:text-neutral-400">
        Results always show on this website. To also get quiz polls in Telegram, connect your own bot.
      </p>

      <form onSubmit={handleAdd} className={`mt-6 space-y-3 p-4 ${card}`}>
        <h2 className="font-semibold">Connect a Telegram bot</h2>
        <p className="text-sm text-neutral-500">
          Create a bot with @BotFather and paste its token. The token is stored encrypted and never shown again.
        </p>
        <input
          type="password"
          value={token}
          onChange={(e) => setToken(e.target.value)}
          placeholder="Bot token, like 123456789:AA..."
          autoComplete="off"
          aria-label="Bot token"
          className={input}
        />
        <input
          type="text"
          value={label}
          onChange={(e) => setLabel(e.target.value)}
          placeholder="Name on this website (optional)"
          maxLength={100}
          aria-label="Name"
          className={input}
        />
        <button type="submit" disabled={!token.trim() || busy} className={buttonPrimary}>
          {busy ? "Checking..." : "Connect"}
        </button>
        {error && <p className={errorBox}>{error}</p>}
      </form>

      <h2 className="mt-10 text-lg font-semibold">Your destinations</h2>
      {list === null ? (
        <p className="mt-4 text-sm text-neutral-500">Loading...</p>
      ) : list.length === 0 ? (
        <p className="mt-4 text-sm text-neutral-500">None yet.</p>
      ) : (
        <ul className={`mt-4 divide-y divide-neutral-200 dark:divide-neutral-800 ${card}`}>
          {list.map((d) => (
            <li key={d.id} className="px-4 py-3">
              <div className="flex items-center justify-between gap-3">
                <div className="min-w-0">
                  <p className="font-medium">
                    {d.label}
                    {d.is_active ? (
                      <span className="ml-2 rounded-full bg-green-100 px-2 py-0.5 text-xs font-medium text-green-800 dark:bg-green-900/40 dark:text-green-300">
                        ready
                      </span>
                    ) : (
                      <span className="ml-2 rounded-full bg-amber-100 px-2 py-0.5 text-xs font-medium text-amber-800 dark:bg-amber-900/40 dark:text-amber-300">
                        pick a chat
                      </span>
                    )}
                  </p>
                  <p className="truncate text-sm text-neutral-500">
                    @{d.bot_username}
                    {d.is_active && ` → ${d.chat_title} (${d.chat_type})`}
                  </p>
                </div>
                <button onClick={() => handleRemove(d)} className={buttonSecondary}>
                  Remove
                </button>
              </div>
              {!d.is_active && <ChooseChat destination={d} onDone={refresh} />}
            </li>
          ))}
        </ul>
      )}
    </>
  );
}

export default function DestinationsPage() {
  return <PageShell title="Destinations">{() => <DestinationsPanel />}</PageShell>;
}

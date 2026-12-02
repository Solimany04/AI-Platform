"use client";

import { FormEvent, useCallback, useEffect, useState } from "react";

import PageShell from "@/components/page-shell";
import { buttonPrimary, buttonSecondary, card, errorBox, formatTime } from "@/components/ui";
import { ApiKey, apiKeys, errorText, User } from "@/lib/api";

const DOCS_URL = "/api/v1/docs/";

function NewKeyBox({ apiKey, onDone }: { apiKey: ApiKey; onDone: () => void }) {
  const [copied, setCopied] = useState(false);

  async function copy() {
    await navigator.clipboard.writeText(apiKey.key ?? "");
    setCopied(true);
  }

  return (
    <div className="mt-6 rounded-lg border border-green-300 bg-green-50 p-4 dark:border-green-800 dark:bg-green-950">
      <p className="font-semibold">Copy your key now</p>
      <p className="mt-1 text-sm text-neutral-700 dark:text-neutral-300">
        This is the only time it is shown. The server keeps only a hash of it, so it cannot show it again.
      </p>
      <code className="mt-3 block break-all rounded bg-white p-3 font-mono text-sm dark:bg-neutral-900">
        {apiKey.key}
      </code>
      <div className="mt-3 flex gap-2">
        <button onClick={copy} className={buttonPrimary}>
          {copied ? "Copied" : "Copy"}
        </button>
        <button onClick={onDone} className={buttonSecondary}>
          I saved it
        </button>
      </div>
    </div>
  );
}

function ApiKeysPanel({ user }: { user: User }) {
  const [list, setList] = useState<ApiKey[] | null>(null);
  const [name, setName] = useState("");
  const [created, setCreated] = useState<ApiKey | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const refresh = useCallback(() => {
    apiKeys.list().then(setList).catch(() => setList([]));
  }, []);
  useEffect(refresh, [refresh]);

  async function handleCreate(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      setCreated(await apiKeys.create(name));
      setName("");
      refresh();
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  async function handleRevoke(apiKey: ApiKey) {
    setError("");
    try {
      await apiKeys.revoke(apiKey.id);
      refresh();
    } catch (err) {
      setError(errorText(err));
    }
  }

  return (
    <>
      <p className="mt-4 text-neutral-600 dark:text-neutral-400">
        Other apps can submit jobs to your PC through the API. Send the key as{" "}
        <code className="font-mono text-sm">Authorization: Bearer &lt;key&gt;</code>. See the{" "}
        <a href={DOCS_URL} className="underline" target="_blank" rel="noreferrer">
          API docs
        </a>
        .
      </p>

      {created && <NewKeyBox apiKey={created} onDone={() => setCreated(null)} />}

      {!user.is_demo && (
        <form onSubmit={handleCreate} className={`mt-6 flex flex-wrap items-center gap-3 p-4 ${card}`}>
          <input
            type="text"
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="Key name, for example: my study app"
            maxLength={100}
            aria-label="Key name"
            className="min-w-0 flex-1 rounded-md border border-neutral-300 bg-transparent px-3 py-1.5 text-sm dark:border-neutral-700"
          />
          <button type="submit" disabled={!name.trim() || busy} className={buttonPrimary}>
            {busy ? "Creating..." : "Create key"}
          </button>
        </form>
      )}
      {error && <p className={errorBox}>{error}</p>}

      <h2 className="mt-10 text-lg font-semibold">Your keys</h2>
      {list === null ? (
        <p className="mt-4 text-sm text-neutral-500">Loading...</p>
      ) : list.length === 0 ? (
        <p className="mt-4 text-sm text-neutral-500">No keys yet.</p>
      ) : (
        <ul className={`mt-4 divide-y divide-neutral-200 dark:divide-neutral-800 ${card}`}>
          {list.map((apiKey) => (
            <li key={apiKey.id} className="flex items-center justify-between gap-3 px-4 py-3">
              <div className="min-w-0">
                <p className={`font-medium ${apiKey.revoked_at ? "text-neutral-400 line-through" : ""}`}>
                  {apiKey.name}
                </p>
                <p className="truncate text-sm text-neutral-500">
                  <code className="font-mono">{apiKey.prefix}...</code> · made {formatTime(apiKey.created_at)} ·{" "}
                  {apiKey.last_used_at ? `last used ${formatTime(apiKey.last_used_at)}` : "never used"}
                  {apiKey.revoked_at && ` · revoked ${formatTime(apiKey.revoked_at)}`}
                </p>
              </div>
              {!apiKey.revoked_at && !user.is_demo && (
                <button onClick={() => handleRevoke(apiKey)} className={buttonSecondary}>
                  Revoke
                </button>
              )}
            </li>
          ))}
        </ul>
      )}
    </>
  );
}

export default function ApiKeysPage() {
  return <PageShell title="API keys">{(user) => <ApiKeysPanel user={user} />}</PageShell>;
}

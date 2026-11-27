"use client";

import { FormEvent, useCallback, useEffect, useState } from "react";

import PageShell from "@/components/page-shell";
import { buttonPrimary, buttonSecondary, card, errorBox, formatTime } from "@/components/ui";
import { errorText, Script, scripts as scriptsApi } from "@/lib/api";

const SAMPLE_URL = "https://github.com/Solimany04/AI-Platform/blob/main/examples/quiz_script.py";

function ScriptsPanel() {
  const [list, setList] = useState<Script[] | null>(null);
  const [file, setFile] = useState<File | null>(null);
  const [notes, setNotes] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [openCode, setOpenCode] = useState<Script | null>(null);
  const [formKey, setFormKey] = useState(0); // bump to clear the file input

  const refresh = useCallback(() => {
    scriptsApi.list().then(setList).catch(() => setList([]));
  }, []);
  useEffect(refresh, [refresh]);

  async function handleUpload(e: FormEvent) {
    e.preventDefault();
    if (!file) return;
    setBusy(true);
    setError("");
    try {
      await scriptsApi.upload(file, notes);
      setFile(null);
      setNotes("");
      setFormKey((k) => k + 1);
      refresh();
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  async function toggleCode(script: Script) {
    setOpenCode(openCode?.id === script.id ? null : await scriptsApi.get(script.id));
  }

  return (
    <>
      <p className="mt-4 text-neutral-600 dark:text-neutral-400">
        Your quiz script runs on your own PC. It needs a function <code className="font-mono">run(text, llm)</code>{" "}
        that returns the polls. Start from the{" "}
        <a href={SAMPLE_URL} className="underline" target="_blank" rel="noreferrer">
          sample script
        </a>
        .
      </p>

      <form key={formKey} onSubmit={handleUpload} className={`mt-6 space-y-3 p-4 ${card}`}>
        <h2 className="font-semibold">Upload a new version</h2>
        <input
          type="file"
          accept=".py"
          aria-label="Script file"
          onChange={(e) => setFile(e.target.files?.[0] ?? null)}
          className="block text-sm"
        />
        <input
          type="text"
          value={notes}
          onChange={(e) => setNotes(e.target.value)}
          placeholder="Notes (optional), for example: shorter explanations"
          maxLength={200}
          className="w-full rounded-md border border-neutral-300 bg-transparent px-3 py-1.5 text-sm dark:border-neutral-700"
        />
        <button type="submit" disabled={!file || busy} className={buttonPrimary}>
          {busy ? "Uploading..." : "Upload"}
        </button>
        {error && <p className={errorBox}>{error}</p>}
      </form>

      <h2 className="mt-10 text-lg font-semibold">Quiz script versions</h2>
      {list === null ? (
        <p className="mt-4 text-sm text-neutral-500">Loading...</p>
      ) : list.length === 0 ? (
        <p className="mt-4 text-sm text-neutral-500">No script yet. Upload one to submit quiz jobs.</p>
      ) : (
        <ul className={`mt-4 divide-y divide-neutral-200 dark:divide-neutral-800 ${card}`}>
          {list.map((script) => (
            <li key={script.id} className="px-4 py-3">
              <div className="flex items-center justify-between gap-3">
                <div className="min-w-0">
                  <p className="font-medium">
                    Version {script.version}
                    {script.is_active && (
                      <span className="ml-2 rounded-full bg-green-100 px-2 py-0.5 text-xs font-medium text-green-800 dark:bg-green-900/40 dark:text-green-300">
                        active
                      </span>
                    )}
                  </p>
                  <p className="truncate text-sm text-neutral-500">
                    {formatTime(script.created_at)}
                    {script.notes && ` · ${script.notes}`}
                  </p>
                </div>
                <div className="flex shrink-0 gap-2">
                  <button onClick={() => toggleCode(script)} className={buttonSecondary}>
                    {openCode?.id === script.id ? "Hide code" : "View code"}
                  </button>
                  {!script.is_active && (
                    <button
                      onClick={async () => {
                        await scriptsApi.activate(script.id);
                        refresh();
                      }}
                      className={buttonSecondary}
                    >
                      Use this version
                    </button>
                  )}
                </div>
              </div>
              {openCode?.id === script.id && (
                <pre className="mt-3 max-h-96 overflow-auto rounded bg-neutral-100 p-3 font-mono text-xs dark:bg-neutral-900">
                  {openCode.code}
                </pre>
              )}
            </li>
          ))}
        </ul>
      )}
    </>
  );
}

export default function ScriptsPage() {
  return <PageShell title="Scripts">{() => <ScriptsPanel />}</PageShell>;
}

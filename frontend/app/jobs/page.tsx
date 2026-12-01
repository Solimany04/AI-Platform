"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { FormEvent, useCallback, useEffect, useState } from "react";

import PageShell from "@/components/page-shell";
import { buttonPrimary, card, errorBox, formatTime, JOB_STATUS_STYLE } from "@/components/ui";
import { Destination, destinations as destinationsApi, errorText, Job, jobs as jobsApi } from "@/lib/api";

const PLACEHOLDER = `What is the capital of Egypt?
A) Alexandria
B) Cairo
Answer: B

Which planet is the Red Planet?
1- Venus
2- Mars
Answer: Mars`;

function NewQuizForm() {
  const router = useRouter();
  const [mode, setMode] = useState<"text" | "file">("text");
  const [text, setText] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [targets, setTargets] = useState<Destination[]>([]);
  const [chosen, setChosen] = useState<Set<string>>(new Set());

  // Active destinations, all ticked by default.
  useEffect(() => {
    destinationsApi
      .list()
      .then((list) => {
        const active = list.filter((d) => d.is_active);
        setTargets(active);
        setChosen(new Set(active.map((d) => d.id)));
      })
      .catch(() => setTargets([]));
  }, []);

  function toggle(id: string) {
    const next = new Set(chosen);
    if (next.has(id)) next.delete(id);
    else next.add(id);
    setChosen(next);
  }

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const input = mode === "file" && file ? { file } : { text };
      const job = await jobsApi.submitQuiz(input, [...chosen]);
      router.push(`/jobs/${job.id}`);
    } catch (err) {
      setError(errorText(err));
      setBusy(false);
    }
  }

  const ready = mode === "text" ? text.trim().length > 0 : file !== null;
  const tab = (active: boolean) =>
    `rounded-md px-3 py-1 text-sm ${active ? "bg-neutral-200 font-medium dark:bg-neutral-800" : "text-neutral-500"}`;

  return (
    <form onSubmit={handleSubmit} className={`mt-6 space-y-3 p-4 ${card}`}>
      <h2 className="font-semibold">New quiz job</h2>
      <p className="text-sm text-neutral-500">One question per block, with a blank line between questions.</p>
      <div className="flex gap-2">
        <button type="button" onClick={() => setMode("text")} className={tab(mode === "text")}>
          Paste text
        </button>
        <button type="button" onClick={() => setMode("file")} className={tab(mode === "file")}>
          Upload .txt
        </button>
      </div>
      {mode === "text" ? (
        <textarea
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder={PLACEHOLDER}
          rows={10}
          dir="auto"
          aria-label="Questions"
          className="w-full rounded-md border border-neutral-300 bg-transparent px-3 py-2 font-mono text-sm dark:border-neutral-700"
        />
      ) : (
        <input
          type="file"
          accept=".txt"
          aria-label="Questions file"
          onChange={(e) => setFile(e.target.files?.[0] ?? null)}
          className="block text-sm"
        />
      )}
      <fieldset className="text-sm">
        <legend className="text-neutral-500">Send the polls to</legend>
        {targets.length === 0 ? (
          <p className="mt-1 text-neutral-500">
            Only this website.{" "}
            <Link href="/destinations" className="underline">
              Connect a Telegram bot
            </Link>{" "}
            to get them in a chat.
          </p>
        ) : (
          targets.map((d) => (
            <label key={d.id} className="mt-1 flex items-center gap-2">
              <input type="checkbox" checked={chosen.has(d.id)} onChange={() => toggle(d.id)} />
              {d.label} <span className="text-neutral-500">({d.chat_title})</span>
            </label>
          ))
        )}
      </fieldset>
      <button type="submit" disabled={!ready || busy} className={buttonPrimary}>
        {busy ? "Submitting..." : "Submit"}
      </button>
      {error && <p className={errorBox}>{error}</p>}
    </form>
  );
}

function JobList() {
  const [list, setList] = useState<Job[] | null>(null);

  const refresh = useCallback(() => {
    jobsApi.list().then(setList).catch(() => setList([]));
  }, []);

  // Refresh every 5 seconds so status changes show up.
  useEffect(() => {
    refresh();
    const timer = setInterval(refresh, 5000);
    return () => clearInterval(timer);
  }, [refresh]);

  return (
    <>
      <h2 className="mt-10 text-lg font-semibold">Your jobs</h2>
      {list === null ? (
        <p className="mt-4 text-sm text-neutral-500">Loading...</p>
      ) : list.length === 0 ? (
        <p className="mt-4 text-sm text-neutral-500">No jobs yet.</p>
      ) : (
        <ul className={`mt-4 divide-y divide-neutral-200 dark:divide-neutral-800 ${card}`}>
          {list.map((job) => (
            <li key={job.id}>
              <Link
                href={`/jobs/${job.id}`}
                className="flex items-center justify-between gap-3 px-4 py-3 hover:bg-neutral-50 dark:hover:bg-neutral-900"
              >
                <div className="min-w-0">
                  <p className="font-medium">
                    <span className="capitalize">{job.task_type}</span>
                    {job.question_count !== null && (
                      <span className="font-normal text-neutral-500"> · {job.question_count} questions</span>
                    )}
                    {job.source === "telegram" && (
                      <span className="font-normal text-neutral-500"> · from Telegram</span>
                    )}
                  </p>
                  <p className="text-sm text-neutral-500">{formatTime(job.queued_at)}</p>
                </div>
                <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${JOB_STATUS_STYLE[job.status]}`}>
                  {job.status}
                </span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}

export default function JobsPage() {
  return (
    <PageShell title="Jobs">
      {() => (
        <>
          <NewQuizForm />
          <JobList />
        </>
      )}
    </PageShell>
  );
}

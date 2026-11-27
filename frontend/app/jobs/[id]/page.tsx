"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import PageShell from "@/components/page-shell";
import { buttonSecondary, card, errorBox, formatTime, JOB_STATUS_STYLE } from "@/components/ui";
import { errorText, JobDetail, jobs as jobsApi, Poll } from "@/lib/api";

const LEVEL_STYLE = {
  info: "text-neutral-700 dark:text-neutral-300",
  warning: "text-amber-700 dark:text-amber-400",
  error: "text-red-700 dark:text-red-400",
};

function PollCard({ poll, number }: { poll: Poll; number: number }) {
  return (
    <li className={`p-4 ${card}`} dir="auto">
      <p className="font-medium">
        <span className="text-neutral-400">{number}. </span>
        {poll.question}
      </p>
      <ul className="mt-2 space-y-1 text-sm">
        {poll.options.map((option, i) => (
          <li
            key={i}
            className={
              i === poll.correct_option_id
                ? "rounded bg-green-50 px-2 py-1 font-medium text-green-800 dark:bg-green-900/30 dark:text-green-300"
                : "px-2 py-1"
            }
          >
            {option}
          </li>
        ))}
      </ul>
      {poll.explanation && <p className="mt-2 text-sm text-neutral-500">{poll.explanation}</p>}
    </li>
  );
}

function JobView({ id }: { id: string }) {
  const [job, setJob] = useState<JobDetail | null>(null);
  const [error, setError] = useState("");

  const refresh = useCallback(() => {
    jobsApi
      .get(id)
      .then(setJob)
      .catch((err) => setError(errorText(err)));
  }, [id]);

  const open = job?.status === "queued" || job?.status === "running";

  // Refresh every 3 seconds while the job can still change.
  useEffect(() => {
    refresh();
  }, [refresh]);
  useEffect(() => {
    if (!open) return;
    const timer = setInterval(refresh, 3000);
    return () => clearInterval(timer);
  }, [open, refresh]);

  async function handleCancel() {
    try {
      setJob(await jobsApi.cancel(id));
    } catch (err) {
      setError(errorText(err));
    }
  }

  if (error && !job) return <p className={errorBox}>{error}</p>;
  if (!job) return <p className="mt-4 text-sm text-neutral-500">Loading...</p>;

  // The newest event that carries a percentage drives the progress bar.
  const pct = [...job.events].reverse().find((e) => e.progress_pct !== null)?.progress_pct ?? 0;

  return (
    <>
      <div className={`mt-6 p-4 ${card}`}>
        <div className="flex items-center justify-between gap-3">
          <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${JOB_STATUS_STYLE[job.status]}`}>
            {job.status}
          </span>
          {open && (
            <button onClick={handleCancel} className={buttonSecondary}>
              Cancel job
            </button>
          )}
        </div>
        <dl className="mt-4 grid grid-cols-[auto_1fr] gap-x-6 gap-y-1 text-sm">
          <dt className="text-neutral-500">Questions</dt>
          <dd>{job.question_count ?? "-"}</dd>
          <dt className="text-neutral-500">Input</dt>
          <dd>{job.attachments.map((a) => a.original_name).join(", ") || "-"}</dd>
          <dt className="text-neutral-500">Script</dt>
          <dd>{job.script_version ? `Version ${job.script_version}` : "-"}</dd>
          <dt className="text-neutral-500">Worker</dt>
          <dd>{job.worker_name ?? "Not picked up yet"}</dd>
          <dt className="text-neutral-500">Submitted</dt>
          <dd>{formatTime(job.queued_at)}</dd>
          {job.finished_at && (
            <>
              <dt className="text-neutral-500">Finished</dt>
              <dd>{formatTime(job.finished_at)}</dd>
            </>
          )}
        </dl>
        {job.status === "queued" && (
          <p className="mt-4 text-sm text-neutral-500">
            Waiting for your PC. Make sure it is running{" "}
            <code className="font-mono">aiplatform-worker run</code>.
          </p>
        )}
        {job.status === "running" && (
          <div className="mt-4 h-2 overflow-hidden rounded-full bg-neutral-200 dark:bg-neutral-800">
            <div className="h-full bg-blue-500 transition-all" style={{ width: `${pct}%` }} />
          </div>
        )}
        {job.error_message && <pre className={`${errorBox} whitespace-pre-wrap font-mono text-xs`}>{job.error_message}</pre>}
        {error && <p className={errorBox}>{error}</p>}
      </div>

      {job.polls && (
        <>
          <h2 className="mt-8 text-lg font-semibold">Polls ({job.polls.length})</h2>
          <ol className="mt-3 space-y-3">
            {job.polls.map((poll, i) => (
              <PollCard key={i} poll={poll} number={i + 1} />
            ))}
          </ol>
        </>
      )}

      <h2 className="mt-8 text-lg font-semibold">Progress</h2>
      <ol className="mt-3 space-y-2 text-sm">
        {job.events.map((event, i) => (
          <li key={i} className="flex gap-3">
            <span className="shrink-0 text-neutral-400">{new Date(event.created_at).toLocaleTimeString()}</span>
            <span className={LEVEL_STYLE[event.level]}>
              {event.message}
              {event.progress_pct !== null && ` (${event.progress_pct}%)`}
            </span>
          </li>
        ))}
      </ol>
    </>
  );
}

export default function JobPage() {
  const { id } = useParams<{ id: string }>();
  return (
    <PageShell title="Quiz job">
      {() => (
        <>
          <Link href="/jobs" className="mt-2 inline-block text-sm text-neutral-500 hover:underline">
            Back to jobs
          </Link>
          <JobView id={id} />
        </>
      )}
    </PageShell>
  );
}

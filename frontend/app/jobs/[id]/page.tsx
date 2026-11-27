"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import PageShell from "@/components/page-shell";
import { buttonSecondary, card, errorBox, formatTime, JOB_STATUS_STYLE } from "@/components/ui";
import { errorText, JobDetail, jobs as jobsApi } from "@/lib/api";

const LEVEL_STYLE = {
  info: "text-neutral-700 dark:text-neutral-300",
  warning: "text-amber-700 dark:text-amber-400",
  error: "text-red-700 dark:text-red-400",
};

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
        {job.error_message && <p className={errorBox}>{job.error_message}</p>}
        {error && <p className={errorBox}>{error}</p>}
      </div>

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

"use client";

import { useCallback, useEffect, useState } from "react";

import { PairingCode, Worker, workers as workersApi } from "@/lib/api";

const STATUS_STYLE: Record<Worker["status"], string> = {
  online: "bg-green-100 text-green-800 dark:bg-green-900/40 dark:text-green-300",
  offline: "bg-neutral-100 text-neutral-700 dark:bg-neutral-800 dark:text-neutral-300",
  revoked: "bg-red-100 text-red-800 dark:bg-red-900/40 dark:text-red-300",
};

// Lists the user's PCs and walks them through pairing a new one.
export default function WorkersPanel() {
  const [list, setList] = useState<Worker[] | null>(null);
  const [pairing, setPairing] = useState<PairingCode | null>(null);

  const refresh = useCallback(() => {
    workersApi.list().then(setList).catch(() => setList([]));
  }, []);

  // Load now, then refresh every 5 seconds so online/offline stays current.
  useEffect(() => {
    refresh();
    const timer = setInterval(refresh, 5000);
    return () => clearInterval(timer);
  }, [refresh]);

  // While a code is on screen, check every 3 seconds for the new worker.
  useEffect(() => {
    if (!pairing) return;
    const count = list?.length ?? 0;
    const timer = setInterval(async () => {
      const latest = await workersApi.list();
      setList(latest);
      if (latest.length > count) setPairing(null);
    }, 3000);
    return () => clearInterval(timer);
  }, [pairing, list?.length]);

  async function handleRevoke(worker: Worker) {
    await workersApi.revoke(worker.id);
    refresh();
  }

  return (
    <section className="mt-10">
      <div className="flex items-center justify-between">
        <h2 className="text-lg font-semibold">Your workers</h2>
        <button
          onClick={async () => setPairing(await workersApi.newCode())}
          className="rounded-md bg-neutral-900 px-3 py-1.5 text-sm font-medium text-white dark:bg-neutral-100 dark:text-neutral-900"
        >
          Add a worker
        </button>
      </div>

      {pairing && (
        <div className="mt-4 rounded-lg border border-neutral-300 p-4 dark:border-neutral-700">
          <p className="text-sm text-neutral-600 dark:text-neutral-400">
            On your PC, run this command. The code works once and expires in 10 minutes.
          </p>
          <code className="mt-3 block rounded bg-neutral-100 px-3 py-2 font-mono text-sm dark:bg-neutral-900">
            {`aiplatform-worker pair ${pairing.server ? `--server ${pairing.server} ` : ""}${pairing.code}`}
          </code>
          <p className="mt-3 text-sm text-neutral-500">Waiting for your PC...</p>
        </div>
      )}

      {list === null ? (
        <p className="mt-4 text-sm text-neutral-500">Loading...</p>
      ) : list.length === 0 ? (
        <p className="mt-4 text-sm text-neutral-500">No workers yet. Add one to run jobs on your PC.</p>
      ) : (
        <ul className="mt-4 divide-y divide-neutral-200 rounded-lg border border-neutral-200 dark:divide-neutral-800 dark:border-neutral-800">
          {list.map((worker) => (
            <li key={worker.id} className="flex items-center justify-between gap-3 px-4 py-3">
              <div className="min-w-0">
                <p className="truncate font-medium">{worker.name}</p>
                <p className="text-sm text-neutral-500">
                  {worker.os}, version {worker.app_version}
                </p>
                <p className="text-sm text-neutral-500">
                  Model:{" "}
                  {worker.models.filter((m) => m.is_available).map((m) => `${m.name} (${m.runtime})`).join(", ") ||
                    "none reported yet"}
                </p>
              </div>
              <div className="flex shrink-0 items-center gap-3">
                <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${STATUS_STYLE[worker.status]}`}>
                  {worker.status}
                </span>
                {worker.status !== "revoked" && (
                  <button onClick={() => handleRevoke(worker)} className="text-sm text-neutral-500 underline">
                    Revoke
                  </button>
                )}
              </div>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

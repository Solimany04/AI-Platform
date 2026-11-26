"use client";

import { useEffect, useState } from "react";

type Status = "checking" | "ok" | "down";

const LABELS: Record<Status, string> = {
  checking: "Checking the API...",
  ok: "API is up",
  down: "API is not reachable. Is Django running on port 8000?",
};

const COLORS: Record<Status, string> = {
  checking: "text-neutral-500",
  ok: "text-green-700 dark:text-green-400",
  down: "text-red-700 dark:text-red-400",
};

// Calls Django through the /api rewrite to prove the two halves are
// wired together. Replaced by real pages in M1b.
export default function ApiStatus() {
  const [status, setStatus] = useState<Status>("checking");

  useEffect(() => {
    fetch("/api/health/")
      .then((res) => (res.ok ? res.json() : Promise.reject(res.status)))
      .then((body) => setStatus(body.status === "ok" ? "ok" : "down"))
      .catch(() => setStatus("down"));
  }, []);

  return <p className={`mt-6 text-sm ${COLORS[status]}`}>{LABELS[status]}</p>;
}

"use client";

import { useEffect, useState } from "react";

type Status = "checking" | "ok" | "down";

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

  const label = {
    checking: "Checking the API...",
    ok: "API is up",
    down: "API is not reachable. Is Django running on port 8000?",
  }[status];

  return <p className={`status status-${status}`}>{label}</p>;
}

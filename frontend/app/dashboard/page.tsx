"use client";

import PageShell from "@/components/page-shell";
import WorkersPanel from "@/components/workers-panel";

export default function DashboardPage() {
  return (
    <PageShell title="Dashboard">
      {(user) => (
        <>
          <p className="mt-4 text-neutral-600 dark:text-neutral-400">
            Signed in as <span className="font-medium text-neutral-900 dark:text-neutral-100">{user.email}</span>.
          </p>
          <WorkersPanel />
        </>
      )}
    </PageShell>
  );
}

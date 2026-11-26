"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { auth, User } from "@/lib/api";

// First private page. Asks Django who is logged in; if nobody is, Django
// answers 403 and we send the visitor to the login page. Jobs and workers
// show up here in later milestones.
export default function DashboardPage() {
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);

  useEffect(() => {
    auth.me().then(setUser).catch(() => router.replace("/login"));
  }, [router]);

  async function handleLogout() {
    await auth.logout();
    router.push("/login");
  }

  if (!user) {
    return <main className="mx-auto max-w-2xl px-4 py-16 text-neutral-500">Loading...</main>;
  }

  return (
    <main className="mx-auto max-w-2xl px-4 py-16">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-semibold tracking-tight">Dashboard</h1>
        <button
          onClick={handleLogout}
          className="rounded-md border border-neutral-300 px-3 py-1.5 text-sm dark:border-neutral-700"
        >
          Log out
        </button>
      </div>
      <p className="mt-4 text-neutral-600 dark:text-neutral-400">
        Signed in as <span className="font-medium text-neutral-900 dark:text-neutral-100">{user.email}</span>.
      </p>
      <p className="mt-2 text-sm text-neutral-500">Your workers and jobs will appear here.</p>
    </main>
  );
}

"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { ReactNode, useEffect, useState } from "react";

import { auth, User } from "@/lib/api";

const LINKS = [
  { href: "/dashboard", label: "Dashboard" },
  { href: "/scripts", label: "Scripts" },
  { href: "/jobs", label: "Jobs" },
  { href: "/destinations", label: "Destinations" },
];

// Shared frame for private pages: checks the login, then shows the nav.
// Logged-out visitors are sent to the login page.
export default function PageShell({ title, children }: { title: string; children: (user: User) => ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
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
    <main className="mx-auto max-w-2xl px-4 py-10">
      <nav className="flex items-center justify-between gap-4 border-b border-neutral-200 pb-4 dark:border-neutral-800">
        <div className="flex gap-4 text-sm">
          {LINKS.map((link) => (
            <Link
              key={link.href}
              href={link.href}
              className={
                pathname.startsWith(link.href)
                  ? "font-semibold"
                  : "text-neutral-500 hover:text-neutral-900 dark:hover:text-neutral-100"
              }
            >
              {link.label}
            </Link>
          ))}
        </div>
        <button
          onClick={handleLogout}
          className="rounded-md border border-neutral-300 px-3 py-1.5 text-sm dark:border-neutral-700"
        >
          Log out
        </button>
      </nav>
      <h1 className="mt-8 text-2xl font-semibold tracking-tight">{title}</h1>
      {children(user)}
    </main>
  );
}

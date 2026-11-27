"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { ApiError, FieldErrors } from "@/lib/api";

type Props = {
  title: string;
  submitLabel: string;
  onSubmit: (email: string, password: string) => Promise<unknown>;
  footer: { text: string; linkLabel: string; href: string };
  children?: React.ReactNode; // shown under the footer, e.g. the demo login
};

// One form for both sign up and log in. Shows Django's field errors
// under the matching input, and general errors above the button.
export default function AuthForm({ title, submitLabel, onSubmit, footer, children }: Props) {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [errors, setErrors] = useState<FieldErrors>({});
  const [busy, setBusy] = useState(false);

  async function handleSubmit(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setErrors({});
    try {
      await onSubmit(email, password);
      router.push("/dashboard");
    } catch (err) {
      setErrors(
        err instanceof ApiError && Object.keys(err.fields).length
          ? err.fields
          : { non_field_errors: ["Something went wrong. Try again."] },
      );
      setBusy(false);
    }
  }

  const input =
    "mt-1 w-full rounded-md border border-neutral-300 bg-transparent px-3 py-2 outline-none focus:border-neutral-900 dark:border-neutral-700 dark:focus:border-neutral-100";

  return (
    <main className="mx-auto max-w-sm px-4 py-16">
      <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
      <form onSubmit={handleSubmit} className="mt-8 space-y-5" noValidate>
        <label className="block text-sm font-medium">
          Email
          <input
            type="email"
            autoComplete="email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            className={input}
          />
          <FieldError messages={errors.email} />
        </label>
        <label className="block text-sm font-medium">
          Password
          <input
            type="password"
            autoComplete={submitLabel === "Sign up" ? "new-password" : "current-password"}
            required
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            className={input}
          />
          <FieldError messages={errors.password} />
        </label>
        <FieldError messages={errors.non_field_errors ?? errors.detail} />
        <button
          type="submit"
          disabled={busy}
          className="w-full rounded-md bg-neutral-900 px-3 py-2 font-medium text-white disabled:opacity-50 dark:bg-neutral-100 dark:text-neutral-900"
        >
          {busy ? "Please wait..." : submitLabel}
        </button>
      </form>
      <p className="mt-6 text-sm text-neutral-600 dark:text-neutral-400">
        {footer.text}{" "}
        <Link href={footer.href} className="font-medium underline">
          {footer.linkLabel}
        </Link>
      </p>
      {children}
    </main>
  );
}

function FieldError({ messages }: { messages?: string[] | string }) {
  if (!messages) return null;
  const list = Array.isArray(messages) ? messages : [messages];
  return (
    <span className="mt-1 block text-sm font-normal text-red-700 dark:text-red-400">
      {list.join(" ")}
    </span>
  );
}

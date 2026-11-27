"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import AuthForm from "@/components/auth-form";
import { auth } from "@/lib/api";

// The public, read-only demo account (D-24). Not a secret: the server
// rebuilds it on every deploy and refuses any change it tries to make.
const DEMO_EMAIL = "demo@example.com";
const DEMO_PASSWORD = "try-the-demo";

export default function LoginPage() {
  return (
    <AuthForm
      title="Log in"
      submitLabel="Log in"
      onSubmit={auth.login}
      footer={{ text: "New here?", linkLabel: "Create an account", href: "/signup" }}
    >
      <DemoLogin />
    </AuthForm>
  );
}

function DemoLogin() {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);

  async function handleClick() {
    setBusy(true);
    setFailed(false);
    try {
      await auth.login(DEMO_EMAIL, DEMO_PASSWORD);
      router.push("/jobs");
    } catch {
      setFailed(true);
      setBusy(false);
    }
  }

  return (
    <section className="mt-10 rounded-lg border border-neutral-300 p-4 text-sm dark:border-neutral-700">
      <h2 className="font-medium">Just looking?</h2>
      <p className="mt-1 text-neutral-600 dark:text-neutral-400">
        Use the read-only demo account to see a finished quiz job. Email{" "}
        <code className="font-mono">{DEMO_EMAIL}</code>, password <code className="font-mono">{DEMO_PASSWORD}</code>.
      </p>
      <button
        onClick={handleClick}
        disabled={busy}
        className="mt-3 rounded-md border border-neutral-300 px-3 py-1.5 font-medium disabled:opacity-50 dark:border-neutral-700"
      >
        {busy ? "Please wait..." : "Log in as the demo user"}
      </button>
      {failed && (
        <p className="mt-2 text-red-700 dark:text-red-400">
          The server may be waking up (about a minute after a quiet spell). Try again shortly.
        </p>
      )}
    </section>
  );
}

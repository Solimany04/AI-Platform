"use client";

import AuthForm from "@/components/auth-form";
import { auth } from "@/lib/api";

export default function LoginPage() {
  return (
    <AuthForm
      title="Log in"
      submitLabel="Log in"
      onSubmit={auth.login}
      footer={{ text: "New here?", linkLabel: "Create an account", href: "/signup" }}
    />
  );
}

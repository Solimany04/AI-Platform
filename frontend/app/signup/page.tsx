"use client";

import AuthForm from "@/components/auth-form";
import { auth } from "@/lib/api";

export default function SignupPage() {
  return (
    <AuthForm
      title="Create your account"
      submitLabel="Sign up"
      onSubmit={auth.signup}
      footer={{ text: "Already have an account?", linkLabel: "Log in", href: "/login" }}
    />
  );
}

"use client";

import { Box, Loader2 } from "lucide-react";
import Link from "next/link";
import { useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { forgotPassword } from "@/lib/api";

export default function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    try {
      const result = await forgotPassword(email.trim());
      setMessage(result.message);
    } catch {
      setMessage("If an account exists for that email, a password reset link has been sent.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="flex min-h-screen items-center justify-center bg-neutral-50 px-4">
      <div className="w-full max-w-sm rounded-2xl border border-neutral-200 bg-white p-8 shadow-sm">
        <Link href="/" className="flex items-center gap-2">
          <span className="flex size-8 items-center justify-center rounded-lg bg-neutral-950 text-white">
            <Box className="size-4" />
          </span>
          <span className="text-sm font-semibold tracking-tight text-neutral-950">Renderly</span>
        </Link>
        <h1 className="mt-6 text-xl font-semibold tracking-tight text-neutral-950">Reset your password</h1>
        <p className="mt-1 text-sm text-neutral-600">
          Enter your email and we will send you a reset link (valid for 1 hour).
          In local development the link appears in the API logs.
        </p>
        <form className="mt-6 space-y-4" onSubmit={onSubmit}>
          <div className="space-y-1.5">
            <label htmlFor="email" className="text-sm text-neutral-700">Email</label>
            <Input id="email" type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
          </div>
          {message && <p role="status" className="text-sm text-emerald-700">{message}</p>}
          <Button type="submit" className="w-full" disabled={busy}>
            {busy ? <Loader2 className="animate-spin" /> : null} Send reset link
          </Button>
        </form>
        <p className="mt-4 text-sm">
          <Link href="/login" className="text-neutral-600 underline-offset-2 hover:underline">
            Back to log in
          </Link>
        </p>
      </div>
    </main>
  );
}

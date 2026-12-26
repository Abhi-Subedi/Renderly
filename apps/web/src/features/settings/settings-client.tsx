"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { getMe } from "@/lib/api";

export function SettingsClient() {
  const meQuery = useQuery({ queryKey: ["me"], queryFn: getMe, retry: false });
  const user = meQuery.data;

  return (
    <main className="mx-auto w-full max-w-2xl space-y-8 px-6 py-10">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Settings</h1>
        <p className="mt-1 text-sm text-muted-foreground">
          Your account is protected by a secure session cookie. Password changes happen via the
          reset flow.
        </p>
      </div>

      <section aria-label="Profile" className="space-y-4 rounded-xl border border-border p-6">
        <h2 className="text-sm font-medium">Profile</h2>
        {meQuery.isLoading ? (
          <p className="text-sm text-muted-foreground">Loading your account…</p>
        ) : meQuery.isError || !user ? (
          <p className="text-sm text-red-400">
            Could not load your account.{" "}
            <Link href="/login" className="underline underline-offset-2">
              Log in again
            </Link>
          </p>
        ) : (
          <>
            <div className="space-y-2">
              <label htmlFor="email" className="text-sm text-muted-foreground">
                Email
              </label>
              <Input id="email" value={user.email} disabled readOnly />
            </div>
            <div className="space-y-2">
              <label htmlFor="display-name" className="text-sm text-muted-foreground">
                Display name
              </label>
              <Input
                id="display-name"
                value={user.display_name ?? ""}
                placeholder="Not set"
                disabled
              />
            </div>
            <p className="text-xs text-muted-foreground">
              Member since {new Date(user.created_at).toLocaleDateString()}
            </p>
            <Button variant="outline" asChild>
              <Link href="/forgot-password">Change password via reset link</Link>
            </Button>
          </>
        )}
      </section>
    </main>
  );
}

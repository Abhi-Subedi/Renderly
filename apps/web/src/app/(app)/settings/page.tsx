import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

export const metadata = { title: "Settings · Renderly" };

export default function SettingsPage() {
  const stubEmail = process.env.NEXT_PUBLIC_DEV_STUB_USER_EMAIL ?? "dev@renderly.local";

  return (
    <main className="mx-auto w-full max-w-2xl space-y-8 px-6 py-10">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Settings</h1>
        <p className="mt-1 text-sm text-muted-foreground">
          Account settings arrive with real authentication in Stage 7
          (ADR-0003). For now you are working as the development stub user.
        </p>
      </div>

      <section aria-label="Profile" className="space-y-4 rounded-xl border border-border p-6">
        <h2 className="text-sm font-medium">Profile (read-only in Stage 1)</h2>
        <div className="space-y-2">
          <label htmlFor="stub-email" className="text-sm text-muted-foreground">
            Email
          </label>
          <Input id="stub-email" value={stubEmail} disabled readOnly />
        </div>
        <div className="space-y-2">
          <label htmlFor="display-name" className="text-sm text-muted-foreground">
            Display name
          </label>
          <Input id="display-name" placeholder="Set in Stage 7" disabled />
        </div>
        <Button disabled>Save changes — Stage 7</Button>
      </section>
    </main>
  );
}

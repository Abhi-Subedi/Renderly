import { AppNav } from "@/components/app-nav";
import { Providers } from "@/components/providers";
import { getApiHealth } from "@/lib/api-health";
import { cn } from "@/lib/utils";

/**
 * Dark application shell for /dashboard, /workspace/[projectId], /settings.
 * The API status below is a real server-side probe (no hard-coded success).
 * The signed-in identity is the development stub user until Stage 7 (ADR-0003).
 */
export default async function AppLayout({ children }: { children: React.ReactNode }) {
  const apiBaseUrl = process.env.API_BASE_URL ?? "http://localhost:8000";
  const health = await getApiHealth(apiBaseUrl);
  const stubEmail = process.env.NEXT_PUBLIC_DEV_STUB_USER_EMAIL ?? "dev@renderly.local";

  return (
    <div className="dark min-h-screen bg-background text-foreground">
      <div className="flex min-h-screen">
        <aside className="hidden w-64 shrink-0 border-r border-border md:flex md:flex-col">
          <AppNav />
          <div className="mt-auto space-y-3 border-t border-border p-4 text-xs">
            <p className="flex items-center gap-2 text-muted-foreground">
              <span
                aria-hidden="true"
                className={cn(
                  "size-2 rounded-full",
                  health.reachable ? "bg-emerald-500" : "bg-red-500",
                )}
              />
              {health.reachable
                ? `API reachable (${health.status})`
                : "API unreachable — run docker compose up"}
            </p>
            <p className="text-muted-foreground">
              {stubEmail}
              <span className="block text-[11px]">development stub user · auth in Stage 7</span>
            </p>
          </div>
        </aside>
        <div className="min-w-0 flex-1">
          <header className="border-b border-border px-4 py-3 md:hidden">
            <AppNav />
          </header>
          <Providers>{children}</Providers>
        </div>
      </div>
    </div>
  );
}

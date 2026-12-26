import { AppNav } from "@/components/app-nav";
import { Providers } from "@/components/providers";
import { UserMenu } from "@/components/user-menu";
import { getApiHealth } from "@/lib/api-health";
import { cn } from "@/lib/utils";

/**
 * Dark application shell for /dashboard, /workspace/[projectId], /settings.
 * The API status is a real server-side probe (no hard-coded success);
 * the signed-in identity comes from the session via UserMenu (Stage 7).
 */
export default async function AppLayout({ children }: { children: React.ReactNode }) {
  const apiBaseUrl = process.env.API_BASE_URL ?? "http://localhost:8000";
  const health = await getApiHealth(apiBaseUrl);

  return (
    <Providers>
      <div className="dark min-h-screen bg-background text-foreground">
        <a
          href="#main-content"
          className="sr-only focus:not-sr-only focus:absolute focus:z-50 focus:bg-primary focus:px-3 focus:py-2 focus:text-primary-foreground"
        >
          Skip to content
        </a>
        <div className="flex min-h-screen">
          <aside className="hidden w-60 shrink-0 border-r border-neutral-800 bg-neutral-950 md:flex md:flex-col">
            <AppNav />
            <div className="mt-auto space-y-3 border-t border-neutral-800 p-3 text-xs">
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
              <UserMenu />
            </div>
          </aside>
          <div className="min-w-0 flex-1">
            <header className="border-b border-neutral-800 bg-neutral-950 px-3 py-2 md:hidden">
              <AppNav />
              <div className="mt-2 border-t border-neutral-800 pt-2">
                <UserMenu />
              </div>
            </header>
            <div id="main-content">{children}</div>
          </div>
        </div>
      </div>
    </Providers>
  );
}

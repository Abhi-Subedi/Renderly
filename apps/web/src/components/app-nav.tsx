"use client";

import { Box, LayoutDashboard, Settings } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";

import { cn } from "@/lib/utils";

const links = [
  { href: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { href: "/settings", label: "Settings", icon: Settings },
];

export function AppNav() {
  const pathname = usePathname();

  return (
    <div className="flex h-full flex-col">
      <Link href="/" className="flex items-center gap-2 px-4 pt-5 pb-6">
        <span className="flex size-8 items-center justify-center rounded-lg bg-primary text-primary-foreground">
          <Box className="size-4" />
        </span>
        <span className="text-sm font-semibold tracking-tight">Renderly</span>
      </Link>

      <nav aria-label="Primary" className="space-y-1 px-3">
        {links.map(({ href, label, icon: Icon }) => {
          const active = pathname === href || pathname.startsWith(`${href}/`);
          return (
            <Link
              key={href}
              href={href}
              aria-current={active ? "page" : undefined}
              className={cn(
                "flex items-center gap-3 rounded-md px-3 py-2 text-sm font-medium transition-colors",
                active
                  ? "bg-primary text-primary-foreground"
                  : "text-muted-foreground hover:bg-muted hover:text-foreground",
              )}
            >
              <Icon className="size-4" />
              {label}
            </Link>
          );
        })}

        <p className="px-3 pt-6 pb-2 text-xs font-medium tracking-wide text-muted-foreground uppercase">
          Workspace
        </p>
        <p className="px-3 py-2 text-sm text-muted-foreground">
          Projects open here once you upload a model (Stage 2).
        </p>
      </nav>
    </div>
  );
}

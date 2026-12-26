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
      <Link
        href="/"
        className="flex h-11 items-center gap-2 border-b border-neutral-800 px-3"
      >
        <span className="flex size-6 items-center justify-center rounded bg-neutral-700 text-white">
          <Box className="size-3.5" />
        </span>
        <span className="text-[13px] font-semibold tracking-tight">Renderly</span>
      </Link>

      <nav aria-label="Primary" className="space-y-0.5 px-2 py-2">
        {links.map(({ href, label, icon: Icon }) => {
          const active = pathname === href || pathname.startsWith(`${href}/`);
          return (
            <Link
              key={href}
              href={href}
              aria-current={active ? "page" : undefined}
              className={cn(
                "flex h-8 items-center gap-2.5 rounded px-2.5 text-[13px] transition-colors",
                active
                  ? "bg-neutral-700 font-medium text-white"
                  : "text-neutral-400 hover:bg-neutral-800 hover:text-neutral-100",
              )}
            >
              <Icon className="size-4" />
              {label}
            </Link>
          );
        })}

        <p className="px-2.5 pt-5 pb-1.5 text-[10px] font-semibold tracking-widest text-neutral-500 uppercase">
          Workspace
        </p>
        <p className="px-2.5 py-1 text-xs leading-relaxed text-neutral-500">
          Projects open here once you upload a model.
        </p>
      </nav>
    </div>
  );
}

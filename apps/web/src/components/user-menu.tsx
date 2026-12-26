"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { LogIn, LogOut } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";

import { Button } from "@/components/ui/button";
import { getMe, logoutUser } from "@/lib/api";

export function UserMenu() {
  const router = useRouter();
  const queryClient = useQueryClient();
  const meQuery = useQuery({ queryKey: ["me"], queryFn: getMe, retry: false });

  const logoutMutation = useMutation({
    mutationFn: logoutUser,
    onSuccess: async () => {
      queryClient.clear();
      router.push("/login");
      router.refresh();
    },
  });

  if (meQuery.isLoading) {
    return <p className="text-xs text-muted-foreground">Loading account…</p>;
  }

  if (!meQuery.data) {
    return (
      <Button size="sm" variant="outline" asChild>
        <Link href="/login">
          <LogIn /> Log in
        </Link>
      </Button>
    );
  }

  return (
    <div className="flex items-center justify-between gap-2">
      <p className="min-w-0 truncate text-xs text-muted-foreground">
        {meQuery.data.email}
      </p>
      <Button
        size="sm"
        variant="ghost"
        disabled={logoutMutation.isPending}
        onClick={() => logoutMutation.mutate()}
      >
        <LogOut /> Log out
      </Button>
    </div>
  );
}

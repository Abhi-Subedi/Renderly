import { FolderOpen } from "lucide-react";

import { Button } from "@/components/ui/button";

export const metadata = { title: "Dashboard · Renderly" };

export default function DashboardPage() {
  return (
    <main className="mx-auto w-full max-w-4xl space-y-8 px-6 py-10">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Dashboard</h1>
        <p className="mt-1 text-sm text-muted-foreground">
          Your projects and renders will live here.
        </p>
      </div>

      <section
        aria-label="Projects"
        className="flex flex-col items-center gap-3 rounded-xl border border-dashed border-border px-6 py-16 text-center"
      >
        <FolderOpen className="size-8 text-muted-foreground" strokeWidth={1.5} />
        <h2 className="text-base font-medium">No projects yet</h2>
        <p className="max-w-sm text-sm text-muted-foreground">
          Uploading a GLB/GLTF model to create your first project arrives in
          Stage 2. Nothing is shown here until real projects exist — no demo
          data.
        </p>
        <Button disabled>Create project — Stage 2</Button>
      </section>
    </main>
  );
}

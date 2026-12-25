"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowRight, FolderOpen, Loader2, Plus } from "lucide-react";
import Link from "next/link";
import { useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { createProject, listProjects } from "@/lib/api";

export function DashboardClient() {
  const queryClient = useQueryClient();
  const [name, setName] = useState("");

  const projectsQuery = useQuery({
    queryKey: ["projects"],
    queryFn: listProjects,
  });

  const createMutation = useMutation({
    mutationFn: (projectName: string) => createProject(projectName),
    onSuccess: () => {
      setName("");
      void queryClient.invalidateQueries({ queryKey: ["projects"] });
    },
  });

  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    const trimmed = name.trim();
    if (trimmed) createMutation.mutate(trimmed);
  };

  const projects = projectsQuery.data ?? [];

  return (
    <main className="mx-auto w-full max-w-4xl space-y-8 px-6 py-10">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Dashboard</h1>
        <p className="mt-1 text-sm text-muted-foreground">
          Create a project, then upload GLB/GLTF models inside its workspace.
        </p>
      </div>

      <form
        onSubmit={onSubmit}
        className="flex flex-col gap-3 rounded-xl border border-border p-4 sm:flex-row sm:items-end"
      >
        <div className="flex-1 space-y-2">
          <label htmlFor="project-name" className="text-sm text-muted-foreground">
            New project name
          </label>
          <Input
            id="project-name"
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="e.g. Summer 2026 product shots"
            maxLength={200}
            required
          />
        </div>
        <Button type="submit" disabled={!name.trim() || createMutation.isPending}>
          {createMutation.isPending ? <Loader2 className="animate-spin" /> : <Plus />}
          Create project
        </Button>
      </form>
      {createMutation.isError && (
        <p className="-mt-4 text-sm text-red-400">
          {createMutation.error instanceof Error
            ? createMutation.error.message
            : "Could not create the project."}
        </p>
      )}

      {projectsQuery.isLoading ? (
        <p className="flex items-center gap-2 text-sm text-muted-foreground">
          <Loader2 className="size-4 animate-spin" /> Loading projects…
        </p>
      ) : projectsQuery.isError ? (
        <div className="rounded-xl border border-red-500/30 p-4 text-sm text-red-300">
          Could not load projects. Is the API running on port 8000?
          <Button
            size="sm"
            variant="outline"
            className="ml-3"
            onClick={() => void projectsQuery.refetch()}
          >
            Retry
          </Button>
        </div>
      ) : projects.length === 0 ? (
        <section
          aria-label="Projects"
          className="flex flex-col items-center gap-3 rounded-xl border border-dashed border-border px-6 py-16 text-center"
        >
          <FolderOpen className="size-8 text-muted-foreground" strokeWidth={1.5} />
          <h2 className="text-base font-medium">No projects yet</h2>
          <p className="max-w-sm text-sm text-muted-foreground">
            Create your first project above — you can upload models into it
            straight away.
          </p>
        </section>
      ) : (
        <ul className="grid gap-3 sm:grid-cols-2">
          {projects.map((project) => (
            <li key={project.id}>
              <Link
                href={`/workspace/${project.id}`}
                className="group flex items-center justify-between gap-3 rounded-xl border border-border p-4 transition-colors hover:bg-muted/50"
              >
                <span className="min-w-0">
                  <span className="block truncate text-sm font-medium">{project.name}</span>
                  <span className="block text-xs text-muted-foreground">
                    {new Date(project.created_at).toLocaleDateString()}
                    {project.description ? ` · ${project.description}` : ""}
                  </span>
                </span>
                <ArrowRight className="size-4 shrink-0 text-muted-foreground transition-transform group-hover:translate-x-0.5" />
              </Link>
            </li>
          ))}
        </ul>
      )}
    </main>
  );
}

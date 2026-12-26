"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowRight, FolderOpen, Loader2, Pencil, Plus, Trash2 } from "lucide-react";
import Link from "next/link";
import { useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  API_BASE_URL,
  createProject,
  deleteProject,
  listProjects,
  listRenderJobs,
  renameProject,
} from "@/lib/api";

export function DashboardClient() {
  const queryClient = useQueryClient();
  const [name, setName] = useState("");

  const projectsQuery = useQuery({
    queryKey: ["projects"],
    queryFn: listProjects,
  });
  const recentJobsQuery = useQuery({
    queryKey: ["recent-jobs"],
    queryFn: () => listRenderJobs(8),
  });

  const createMutation = useMutation({
    mutationFn: (projectName: string) => createProject(projectName),
    onSuccess: () => {
      setName("");
      void queryClient.invalidateQueries({ queryKey: ["projects"] });
    },
  });

  const [editingId, setEditingId] = useState<string | null>(null);
  const [editName, setEditName] = useState("");

  const renameMutation = useMutation({
    mutationFn: ({ id, name: newName }: { id: string; name: string }) =>
      renameProject(id, newName),
    onSuccess: () => {
      setEditingId(null);
      void queryClient.invalidateQueries({ queryKey: ["projects"] });
    },
  });
  const deleteMutation = useMutation({
    mutationFn: (id: string) => deleteProject(id),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["projects"] }),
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
            <li key={project.id} className="rounded-xl border border-border p-4">
              {editingId === project.id ? (
                <form
                  className="flex gap-2"
                  onSubmit={(e) => {
                    e.preventDefault();
                    if (editName.trim()) renameMutation.mutate({ id: project.id, name: editName.trim() });
                  }}
                >
                  <Input
                    value={editName}
                    onChange={(e) => setEditName(e.target.value)}
                    aria-label="Project name"
                    maxLength={200}
                    autoFocus
                  />
                  <Button type="submit" size="sm" disabled={renameMutation.isPending}>
                    Save
                  </Button>
                  <Button
                    type="button"
                    size="sm"
                    variant="ghost"
                    onClick={() => setEditingId(null)}
                  >
                    Cancel
                  </Button>
                </form>
              ) : (
                <>
                  <Link
                    href={`/workspace/${project.id}`}
                    className="group flex items-center justify-between gap-3"
                  >
                    <span className="min-w-0">
                      <span className="block truncate text-sm font-medium">{project.name}</span>
                      <span className="block text-xs text-muted-foreground">
                        {project.model_count} model{project.model_count === 1 ? "" : "s"} ·{" "}
                        {project.render_count} render{project.render_count === 1 ? "" : "s"} ·{" "}
                        {new Date(project.created_at).toLocaleDateString()}
                        {project.description ? ` · ${project.description}` : ""}
                      </span>
                    </span>
                    <ArrowRight className="size-4 shrink-0 text-muted-foreground transition-transform group-hover:translate-x-0.5" />
                  </Link>
                  <div className="mt-3 flex gap-2 border-t border-border pt-3">
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => {
                        setEditingId(project.id);
                        setEditName(project.name);
                      }}
                    >
                      <Pencil /> Rename
                    </Button>
                    <Button
                      size="sm"
                      variant="ghost"
                      disabled={deleteMutation.isPending}
                      onClick={() => {
                        if (
                          window.confirm(
                            `Delete project "${project.name}" and all its models and renders? This cannot be undone.`,
                          )
                        ) {
                          deleteMutation.mutate(project.id);
                        }
                      }}
                    >
                      <Trash2 className="text-red-300" /> Delete
                    </Button>
                  </div>
                </>
              )}
            </li>
          ))}
        </ul>
      )}

      {recentJobsQuery.data && recentJobsQuery.data.length > 0 && (
        <section aria-label="Recent renders">
          <h2 className="text-base font-medium">Recent renders</h2>
          <ul className="mt-3 grid grid-cols-2 gap-3 md:grid-cols-4">
            {recentJobsQuery.data.map((job) => (
              <li key={job.id} className="overflow-hidden rounded-xl border border-border">
                <Link href={job.project_id ? `/workspace/${job.project_id}` : "/dashboard"}>
                  {job.thumbnail_url ? (
                    // eslint-disable-next-line @next/next/no-img-element
                    <img
                      src={`${API_BASE_URL}${job.thumbnail_url}`}
                      alt={`${job.angle_name} render`}
                      className="aspect-square w-full object-cover"
                    />
                  ) : (
                    <div className="flex aspect-square items-center justify-center bg-muted text-xs text-muted-foreground">
                      {job.status}
                    </div>
                  )}
                  <div className="p-2 text-xs text-muted-foreground">
                    <span className="font-medium text-foreground">{job.angle_name}</span> ·{" "}
                    {job.status} · {new Date(job.created_at).toLocaleDateString()}
                  </div>
                </Link>
              </li>
            ))}
          </ul>
        </section>
      )}
    </main>
  );
}

import { Box, Layers, SlidersHorizontal } from "lucide-react";

/**
 * Stage 1 shell only. The 3D viewport (Stage 2), automatic scene
 * preparation (Stage 3), rendering (Stage 4), and presets (Stage 5)
 * are intentionally NOT implemented here — panels say so plainly.
 */
export default async function WorkspacePage({
  params,
}: {
  params: Promise<{ projectId: string }>;
}) {
  const { projectId } = await params;

  return (
    <main className="flex min-h-[calc(100vh-57px)] flex-col">
      <div className="border-b border-border px-6 py-4">
        <h1 className="truncate text-lg font-semibold tracking-tight">
          Project <span className="font-mono text-sm">{projectId}</span>
        </h1>
        <p className="text-sm text-muted-foreground">
          Workspace shell — 3D editing arrives in Stages 2–5.
        </p>
      </div>

      <div className="grid flex-1 gap-4 p-4 lg:grid-cols-[240px_1fr_280px]">
        <section aria-label="Assets" className="rounded-xl border border-border p-4">
          <h2 className="flex items-center gap-2 text-sm font-medium">
            <Layers className="size-4" /> Model assets
          </h2>
          <p className="mt-3 text-sm text-muted-foreground">
            GLB/GLTF upload arrives in Stage 2. No files are loaded in this
            shell.
          </p>
        </section>

        <section
          aria-label="3D viewport"
          className="flex min-h-80 flex-col items-center justify-center gap-3 rounded-xl border border-border bg-gradient-to-b from-muted/40 to-transparent p-6 text-center"
        >
          <Box className="size-12 text-muted-foreground" strokeWidth={1.25} />
          <p className="text-sm font-medium">3D viewport — Stage 2</p>
          <p className="max-w-xs text-sm text-muted-foreground">
            The interactive model viewer will appear here. Automatic scene
            preparation (Stage 3) and Eevee rendering (Stage 4) plug into this
            space.
          </p>
        </section>

        <section aria-label="Presets and rendering" className="rounded-xl border border-border p-4">
          <h2 className="flex items-center gap-2 text-sm font-medium">
            <SlidersHorizontal className="size-4" /> Preset &amp; render
          </h2>
          <p className="mt-3 text-sm text-muted-foreground">
            Rendering presets and multi-angle generation arrive in Stage 5.
          </p>
        </section>
      </div>
    </main>
  );
}

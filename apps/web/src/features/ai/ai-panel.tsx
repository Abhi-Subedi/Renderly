"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, Loader2, RefreshCw, Sparkles, Trash2, Upload, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  aiBackgroundUrl,
  cancelAIBackground,
  createAIBackground,
  deleteBackground,
  getAIBackground,
  libraryContentUrl,
  listBackgroundLibrary,
  listMyBackgrounds,
  materializeBackground,
  proposeScene,
  uploadBackground,
  type AIBackground,
  type ConversationMessage,
  type SceneProposal,
} from "@/lib/api";
import type { SceneConfig } from "@/features/scene/scene-config";

interface AIPanelProps {
  modelId: string | null;
  config: SceneConfig;
  disabled: boolean;
  onApplyConfig: (config: SceneConfig) => void;
}

const EXAMPLE_PROMPTS = [
  "Make it look like a premium luxury advertisement",
  "Clean white ecommerce background, bright and minimal",
  "Moody cinematic scene with dramatic rim light",
];

export function AIPanel({ modelId, config, disabled, onApplyConfig }: AIPanelProps) {
  const [prompt, setPrompt] = useState("");
  const [messages, setMessages] = useState<ConversationMessage[]>([]);
  const [proposal, setProposal] = useState<SceneProposal | null>(null);
  const [proposalApplied, setProposalApplied] = useState(false);
  const [assistantError, setAssistantError] = useState<string | null>(null);
  const [bgPrompt, setBgPrompt] = useState("Warm sunset studio backdrop");
  const [bgId, setBgId] = useState<string | null>(null);
  const [bgError, setBgError] = useState<string | null>(null);

  const proposalMutation = useMutation({
    mutationFn: (text: string) =>
      proposeScene({ prompt: text, current_config: config, messages, model_id: modelId }),
    onSuccess: (result, text) => {
      setProposal(result);
      setProposalApplied(false);
      setMessages((prev) => [
        ...prev,
        { role: "user", content: text },
        { role: "assistant", content: result.summary || "Here is a proposed scene." },
      ]);
    },
    onError: (error) =>
      setAssistantError(error instanceof Error ? error.message : "The AI assistant failed."),
  });

  const bgQuery = useQuery({
    queryKey: ["ai-background", bgId],
    queryFn: () => getAIBackground(bgId as string),
    enabled: bgId !== null,
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      return status === "queued" || status === "processing" ? 1500 : false;
    },
  });
  const bg = bgQuery.data;
  const bgBusy = bg?.status === "queued" || bg?.status === "processing";

  const bgMutation = useMutation({
    mutationFn: () => createAIBackground({ model_id: modelId, prompt: bgPrompt }),
    onSuccess: (created) => setBgId(created.id),
    onError: (error) =>
      setBgError(error instanceof Error ? error.message : "Background generation failed."),
  });
  const bgCancelMutation = useMutation({
    mutationFn: (id: string) => cancelAIBackground(id),
  });

  const sendPrompt = (text: string) => {
    const trimmed = text.trim();
    if (!trimmed || disabled) return;
    setAssistantError(null);
    proposalMutation.mutate(trimmed);
  };

  const applyProposal = () => {
    if (!proposal) return;
    onApplyConfig(proposal.config);
    setProposalApplied(true);
  };

  const queryClient = useQueryClient();
  const uploadInputRef = useRef<HTMLInputElement>(null);
  const [libraryEntryId, setLibraryEntryId] = useState("minimal-studio");
  const [hdriEntryId, setHdriEntryId] = useState("studio-hdri");

  const libraryQuery = useQuery({ queryKey: ["bg-library"], queryFn: listBackgroundLibrary });
  const library = libraryQuery.data ?? [];
  const backdropEntries = library.filter((e) => e.kind === "backdrop");
  const hdriEntries = library.filter((e) => e.kind === "hdri");
  const myBackgroundsQuery = useQuery({
    queryKey: ["my-backgrounds"],
    queryFn: listMyBackgrounds,
  });

  const applyBackgroundObject = (target: AIBackground) => {
    if (target.status !== "completed") return;
    if (target.kind === "hdri") {
      onApplyConfig({
        ...config,
        environment: { hdri_id: target.id, hdri_url: aiBackgroundUrl(target.id) },
      });
    } else {
      onApplyConfig({
        ...config,
        background: {
          ...config.background,
          type: "image",
          image_id: target.id,
          image_url: aiBackgroundUrl(target.id),
        },
      });
    }
  };

  const applyBackground = () => {
    if (bg) applyBackgroundObject(bg);
  };

  const materializeMutation = useMutation({
    mutationFn: (entryId: string) => materializeBackground(entryId, modelId),
    onSuccess: (created) => {
      applyBackgroundObject(created);
      void queryClient.invalidateQueries({ queryKey: ["my-backgrounds"] });
    },
    onError: (e) => setBgError(e instanceof Error ? e.message : "Could not apply library background."),
  });

  const uploadMutation = useMutation({
    mutationFn: (file: File) => uploadBackground(file, modelId),
    onSuccess: (created) => {
      setBgId(created.id);
      void queryClient.invalidateQueries({ queryKey: ["my-backgrounds"] });
    },
    onError: (e) => setBgError(e instanceof Error ? e.message : "Upload failed."),
  });

  const deleteBgMutation = useMutation({
    mutationFn: (id: string) => deleteBackground(id),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["my-backgrounds"] }),
  });

  useEffect(() => {
    if (backdropEntries.length && !backdropEntries.some((e) => e.id === libraryEntryId)) {
      setLibraryEntryId(backdropEntries[0].id);
    }
    if (hdriEntries.length && !hdriEntries.some((e) => e.id === hdriEntryId)) {
      setHdriEntryId(hdriEntries[0].id);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [libraryQuery.data]);

  return (
    <section aria-label="AI scene assistant" className="rounded-lg border border-neutral-800 bg-neutral-950/50 p-3">
      <h2 className="flex items-center gap-2 text-sm font-medium">
        <Sparkles className="size-4" /> AI scene assistant
      </h2>
      <p className="mt-1 text-xs text-muted-foreground">
        Describe the look you want — AI proposes validated scene settings for your approval.
        Your model geometry is never changed.
      </p>

      <div className="mt-3 flex flex-wrap gap-1.5">
        {EXAMPLE_PROMPTS.map((example) => (
          <button
            key={example}
            type="button"
            className="rounded-full border border-border px-2.5 py-1 text-[11px] text-muted-foreground hover:bg-muted hover:text-foreground"
            disabled={disabled || proposalMutation.isPending}
            onClick={() => sendPrompt(example)}
          >
            {example}
          </button>
        ))}
      </div>

      <form
        className="mt-3 flex gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          sendPrompt(prompt);
          setPrompt("");
        }}
      >
        <Input
          value={prompt}
          onChange={(e) => setPrompt(e.target.value)}
          placeholder="e.g. Make it look premium and cinematic…"
          disabled={disabled || proposalMutation.isPending}
          maxLength={500}
        />
        <Button type="submit" size="sm" disabled={disabled || proposalMutation.isPending || !prompt.trim()}>
          {proposalMutation.isPending ? <Loader2 className="animate-spin" /> : <Sparkles />}
          Propose
        </Button>
      </form>
      {assistantError && <p className="mt-2 text-xs text-red-400">{assistantError}</p>}

      {proposal && (
        <div className="mt-3 space-y-2 rounded-lg border border-border bg-muted/30 p-3">
          <p className="text-xs font-medium">Proposed scene</p>
          {proposal.summary && <p className="text-xs text-muted-foreground">{proposal.summary}</p>}
          {proposal.changes.length > 0 ? (
            <ul className="space-y-0.5 text-xs text-muted-foreground">
              {proposal.changes.slice(0, 8).map((change) => (
                <li key={change.path} className="truncate">
                  <code>{change.path}</code>: {JSON.stringify(change.from)} →{" "}
                  <span className="text-foreground">{JSON.stringify(change.to)}</span>
                </li>
              ))}
              {proposal.changes.length > 8 && <li>…and {proposal.changes.length - 8} more</li>}
            </ul>
          ) : (
            <p className="text-xs text-muted-foreground">No changes proposed.</p>
          )}
          {proposal.warnings.length > 0 && (
            <p className="text-[11px] text-amber-300">{proposal.warnings.join(" ")}</p>
          )}
          <div className="flex gap-2 pt-1">
            <Button size="sm" disabled={proposalApplied} onClick={applyProposal}>
              <Check /> {proposalApplied ? "Applied" : "Approve & apply"}
            </Button>
            <Button size="sm" variant="ghost" onClick={() => setProposal(null)}>
              <X /> Discard
            </Button>
          </div>
          <p className="text-[11px] text-muted-foreground">
            Not quite right? Send a follow-up prompt to refine — the conversation is kept as
            context.
          </p>
        </div>
      )}

      <div className="mt-5 border-t border-border pt-4">
        <h3 className="text-sm font-medium">AI background</h3>
        <p className="mt-1 text-xs text-muted-foreground">
          Generated backdrops are composited behind your real rendered model. Shadows and
          reflections may not perfectly match the image.
        </p>
        <form
          className="mt-3 flex gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            setBgError(null);
            bgMutation.mutate();
          }}
        >
          <Input
            value={bgPrompt}
            onChange={(e) => setBgPrompt(e.target.value)}
            disabled={disabled || bgBusy || bgMutation.isPending}
            maxLength={500}
          />
          <Button type="submit" size="sm" disabled={disabled || bgBusy || bgMutation.isPending || !bgPrompt.trim()}>
            {bgMutation.isPending || bgBusy ? <Loader2 className="animate-spin" /> : <Sparkles />}
            Generate
          </Button>
        </form>
        {bgError && <p className="mt-2 text-xs text-red-400">{bgError}</p>}
        {bg && (
          <div className="mt-3 space-y-2">
            <p className="text-xs text-muted-foreground">
              Status: <span className="font-medium text-foreground">{bg.status}</span>
              {bg.width && bg.height ? ` · ${bg.width}×${bg.height}` : ""}
              {bg.provider ? ` · provider: ${bg.provider}` : ""}
            </p>
            {bg.status === "failed" && bg.error_message && (
              <p className="text-xs text-red-400">{bg.error_message}</p>
            )}
            {bgBusy && (
              <Button
                size="sm"
                variant="outline"
                disabled={bgCancelMutation.isPending}
                onClick={() => bgCancelMutation.mutate(bg.id)}
              >
                <X /> Cancel generation
              </Button>
            )}
            {bg.status === "completed" && (
              <>
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img
                  src={aiBackgroundUrl(bg.id)}
                  alt="AI-generated background preview"
                  className="w-full rounded-lg border border-border"
                />
                <div className="flex gap-2">
                  <Button size="sm" onClick={applyBackground}>
                    <Check /> Apply to scene
                  </Button>
                  <Button
                    size="sm"
                    variant="outline"
                    disabled={bgMutation.isPending}
                    onClick={() => {
                      setBgError(null);
                      bgMutation.mutate();
                    }}
                  >
                    <RefreshCw /> Regenerate
                  </Button>
                </div>
              </>
            )}
          </div>
        )}
      </div>

      <div className="mt-5 border-t border-border pt-4">
        <h3 className="text-sm font-medium">Background library</h3>
        <p className="mt-1 text-xs text-muted-foreground">
          Built-in backdrops and HDRI environments — no generation needed. HDRI entries light
          the scene; they are not backdrops.
        </p>
        <div className="mt-3 space-y-3">
          <div>
            <label htmlFor="library-backdrop" className="text-xs text-muted-foreground">
              Backdrop
            </label>
            <div className="mt-1 flex gap-2">
              <select
                id="library-backdrop"
                className="flex h-9 flex-1 rounded-md border border-input bg-background px-2 text-sm"
                value={libraryEntryId}
                disabled={disabled || libraryQuery.isLoading}
                onChange={(e) => setLibraryEntryId(e.target.value)}
              >
                {backdropEntries.map((entry) => (
                  <option key={entry.id} value={entry.id}>
                    {entry.name} ({entry.category})
                  </option>
                ))}
              </select>
              <Button
                size="sm"
                disabled={disabled || materializeMutation.isPending}
                onClick={() => materializeMutation.mutate(libraryEntryId)}
              >
                Apply
              </Button>
            </div>
            {libraryEntryId && (
              // eslint-disable-next-line @next/next/no-img-element
              <img
                src={libraryContentUrl(libraryEntryId)}
                alt="Selected library backdrop preview"
                className="mt-2 h-24 w-full rounded-lg border border-border object-cover"
              />
            )}
          </div>
          <div>
            <label htmlFor="library-hdri" className="text-xs text-muted-foreground">
              HDRI environment (lighting)
            </label>
            <div className="mt-1 flex gap-2">
              <select
                id="library-hdri"
                className="flex h-9 flex-1 rounded-md border border-input bg-background px-2 text-sm"
                value={hdriEntryId}
                disabled={disabled || libraryQuery.isLoading}
                onChange={(e) => setHdriEntryId(e.target.value)}
              >
                {hdriEntries.map((entry) => (
                  <option key={entry.id} value={entry.id}>
                    {entry.name}
                  </option>
                ))}
              </select>
              <Button
                size="sm"
                variant="outline"
                disabled={disabled || materializeMutation.isPending}
                onClick={() => materializeMutation.mutate(hdriEntryId)}
              >
                Apply HDRI
              </Button>
            </div>
          </div>
          <div>
            <Button
              size="sm"
              variant="outline"
              disabled={disabled || uploadMutation.isPending}
              onClick={() => uploadInputRef.current?.click()}
            >
              <Upload /> Upload your own backdrop (PNG/JPEG/WebP)
            </Button>
            <input
              ref={uploadInputRef}
              type="file"
              accept=".png,.jpg,.jpeg,.webp,image/png,image/jpeg,image/webp"
              className="hidden"
              onChange={(e) => {
                const file = e.target.files?.[0];
                if (file) {
                  setBgError(null);
                  uploadMutation.mutate(file);
                }
                e.target.value = "";
              }}
            />
          </div>
        </div>

        {myBackgroundsQuery.data && myBackgroundsQuery.data.length > 0 && (
          <div className="mt-4">
            <h4 className="text-xs font-medium text-muted-foreground">Your backgrounds</h4>
            <ul className="mt-2 grid grid-cols-3 gap-2">
              {myBackgroundsQuery.data.slice(0, 9).map((item) => (
                <li key={item.id} className="relative overflow-hidden rounded-lg border border-border">
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img
                    src={aiBackgroundUrl(item.id)}
                    alt={item.prompt}
                    className="h-16 w-full object-cover"
                  />
                  <div className="flex items-center justify-between gap-1 p-1.5">
                    <button
                      type="button"
                      className="text-[11px] font-medium underline-offset-2 hover:underline"
                      disabled={disabled || item.status !== "completed"}
                      onClick={() => applyBackgroundObject(item)}
                    >
                      {item.kind === "hdri" ? "Use HDRI" : "Apply"}
                    </button>
                    <button
                      type="button"
                      aria-label={`Delete ${item.prompt}`}
                      className="text-muted-foreground hover:text-red-300"
                      disabled={deleteBgMutation.isPending}
                      onClick={() => {
                        if (window.confirm("Delete this background?")) {
                          deleteBgMutation.mutate(item.id);
                        }
                      }}
                    >
                      <Trash2 className="size-3.5" />
                    </button>
                  </div>
                  <span className="absolute top-1 left-1 rounded bg-black/60 px-1.5 py-0.5 text-[10px] text-white">
                    {item.kind}
                  </span>
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>
    </section>
  );
}

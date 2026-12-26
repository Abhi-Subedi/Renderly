"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import { Check, Loader2, RefreshCw, Sparkles, X } from "lucide-react";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  aiBackgroundUrl,
  cancelAIBackground,
  createAIBackground,
  getAIBackground,
  proposeScene,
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

  const applyBackground = () => {
    if (!bg || bg.status !== "completed") return;
    onApplyConfig({
      ...config,
      background: {
        ...config.background,
        type: "image",
        image_id: bg.id,
        image_url: aiBackgroundUrl(bg.id),
      },
    });
  };

  return (
    <section aria-label="AI scene assistant" className="rounded-xl border border-border p-4">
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
    </section>
  );
}

"use client";

import {
  Bookmark,
  Circle,
  Clapperboard,
  Gem,
  Lightbulb,
  Loader2,
  ShoppingBag,
  Sun,
  Trash2,
  type LucideIcon,
} from "lucide-react";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import type { Preset } from "@/lib/api";

const ICONS: Record<string, LucideIcon> = {
  lightbulb: Lightbulb,
  gem: Gem,
  circle: Circle,
  clapperboard: Clapperboard,
  "shopping-bag": ShoppingBag,
  sun: Sun,
  bookmark: Bookmark,
};

interface PresetGalleryProps {
  presets: Preset[];
  loading: boolean;
  error: boolean;
  appliedPresetId: string | null;
  customized: boolean;
  disabled: boolean;
  onApply: (preset: Preset) => void;
  onReset: () => void;
  onSaveCustom?: (name: string) => void;
  onDeleteCustom?: (presetId: string) => void;
  savingCustom?: boolean;
}

export function PresetGallery({
  presets,
  loading,
  error,
  appliedPresetId,
  customized,
  disabled,
  onApply,
  onReset,
  onSaveCustom,
  onDeleteCustom,
  savingCustom,
}: PresetGalleryProps) {
  const [customName, setCustomName] = useState("");
  return (
    <section aria-label="Rendering presets" className="rounded-lg border border-neutral-800 bg-neutral-950/50 p-3">
      <div className="flex items-center justify-between">
        <h2 className="text-sm font-medium">Presets</h2>
        {appliedPresetId && (
          <button
            type="button"
            className="text-xs text-muted-foreground underline-offset-2 hover:underline"
            onClick={onReset}
          >
            Reset changes
          </button>
        )}
      </div>

      {onSaveCustom && (
        <form
          className="mt-3 flex gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            if (customName.trim()) {
              onSaveCustom(customName.trim());
              setCustomName("");
            }
          }}
        >
          <input
            value={customName}
            onChange={(e) => setCustomName(e.target.value)}
            placeholder="Name your current scene…"
            aria-label="Custom preset name"
            className="h-9 min-w-0 flex-1 rounded-md border border-input bg-transparent px-3 text-sm"
            maxLength={120}
            disabled={disabled || savingCustom}
          />
          <Button type="submit" size="sm" variant="outline" disabled={disabled || savingCustom || !customName.trim()}>
            Save preset
          </Button>
        </form>
      )}

      {loading ? (
        <p className="mt-3 flex items-center gap-2 text-sm text-muted-foreground">
          <Loader2 className="size-4 animate-spin" /> Loading presets…
        </p>
      ) : error ? (
        <p className="mt-3 text-sm text-red-400">
          Could not load presets. Is the API running on port 8000?
        </p>
      ) : (
        <ul className="mt-3 grid grid-cols-2 gap-2">
          {presets.map((preset) => {
            const Icon = ICONS[preset.thumbnail.icon] ?? Circle;
            const applied = preset.id === appliedPresetId;
            const gradient =
              preset.thumbnail.gradient_from !== preset.thumbnail.gradient_to
                ? `linear-gradient(135deg, ${preset.thumbnail.gradient_from}, ${preset.thumbnail.gradient_to})`
                : preset.thumbnail.background_color;
            return (
              <li key={preset.id}>
                <div
                  className={cn(
                    "h-full rounded-lg border p-2 transition-colors",
                    applied ? "border-primary bg-primary/5" : "border-border",
                  )}
                >
                  <div
                    className="flex h-16 items-center justify-center rounded-md"
                    style={{ background: gradient }}
                  >
                    <span className="rounded-full bg-white/85 p-1.5 text-neutral-900">
                      <Icon className="size-4" />
                    </span>
                  </div>
                  <p className="mt-2 truncate text-sm font-medium">{preset.name}</p>
                  <p className="text-[11px] text-muted-foreground">
                    {preset.category} · v{preset.version}
                  </p>
                  <p className="mt-1 line-clamp-2 min-h-8 text-xs text-muted-foreground">
                    {preset.description}
                  </p>
                  <Button
                    size="sm"
                    variant={applied ? "default" : "outline"}
                    className="mt-2 w-full"
                    disabled={disabled}
                    onClick={() => onApply(preset)}
                  >
                    {applied ? (customized ? "Applied · customized" : "Applied") : "Apply"}
                  </Button>
                  {preset.source === "custom" && onDeleteCustom && (
                    <button
                      type="button"
                      aria-label={`Delete preset ${preset.name}`}
                      className="mt-2 inline-flex items-center gap-1 text-xs text-muted-foreground hover:text-red-300"
                      onClick={() => {
                        if (window.confirm(`Delete preset "${preset.name}"?`)) {
                          onDeleteCustom(preset.id);
                        }
                      }}
                    >
                      <Trash2 className="size-3.5" /> Delete preset
                    </button>
                  )}
                </div>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}

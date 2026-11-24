import type { ReactNode } from "react";
import { Circle, CircleOff, Image, ImageOff, Lock, SlidersHorizontal } from "lucide-react";
import { Popover } from "../Popover";

const inputClass =
  "w-full rounded-lg border border-line bg-canvas px-3 py-2 text-sm text-ink placeholder:text-muted/70 outline-none transition focus:border-accent";

function Field({
  label,
  hint,
  children,
}: {
  label: string;
  hint?: string;
  children: ReactNode;
}) {
  return (
    <div>
      <div className="mb-1.5 flex items-baseline justify-between gap-2">
        <span className="text-[11px] font-semibold uppercase tracking-wider text-muted">
          {label}
        </span>
        {hint && <span className="text-[10px] text-muted">{hint}</span>}
      </div>
      {children}
    </div>
  );
}

type SettingsPopoverProps = {
  open: boolean;
  token: string;
  showMissingLogos: boolean;
  transparentChips: boolean;
  onToggle: () => void;
  onClose: () => void;
  onTokenChange: (value: string) => void;
  onToggleMissingLogos: () => void;
  onToggleTransparentChips: () => void;
  onGenerate: () => void;
};

export function SettingsPopover({
  open,
  token,
  showMissingLogos,
  transparentChips,
  onToggle,
  onClose,
  onTokenChange,
  onToggleMissingLogos,
  onToggleTransparentChips,
  onGenerate,
}: SettingsPopoverProps) {
  return (
    <Popover
      title="Advanced"
      trigger={<SlidersHorizontal className="h-4 w-4" />}
      open={open}
      onToggle={onToggle}
      onClose={onClose}
      width="w-80"
    >
      <div className="space-y-4">
        <Field label="GitHub token" hint="Optional">
          <div className="relative">
            <Lock className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted" />
            <input
              type="password"
              className={`${inputClass} pl-9`}
              placeholder="Avoids API rate limits"
              value={token}
              onChange={(e) => onTokenChange(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && onGenerate()}
              aria-label="GitHub token"
            />
          </div>
        </Field>

        <Field label="Display">
          <div className="grid grid-cols-1 gap-1.5">
            <button
              type="button"
              onClick={onToggleMissingLogos}
              className={`flex items-center justify-between rounded-md border px-2.5 py-2 text-xs transition cursor-pointer ${
                showMissingLogos
                  ? "border-accent bg-accent/10 text-ink"
                  : "border-line bg-canvas/60 text-muted hover:text-ink"
              }`}
              title="Show packages that did not resolve to an icon."
            >
              <span className="flex items-center gap-2">
                {showMissingLogos ? (
                  <Image className="h-4 w-4" />
                ) : (
                  <ImageOff className="h-4 w-4" />
                )}
                Packages without logos
              </span>
              <span className="font-mono text-[10px] uppercase">
                {showMissingLogos ? "Shown" : "Hidden"}
              </span>
            </button>

            <button
              type="button"
              onClick={onToggleTransparentChips}
              className={`flex items-center justify-between rounded-md border px-2.5 py-2 text-xs transition cursor-pointer ${
                transparentChips
                  ? "border-accent bg-accent/10 text-ink"
                  : "border-line bg-canvas/60 text-muted hover:text-ink"
              }`}
              title="Remove the plate behind each logo."
            >
              <span className="flex items-center gap-2">
                {transparentChips ? (
                  <CircleOff className="h-4 w-4" />
                ) : (
                  <Circle className="h-4 w-4" />
                )}
                Transparent plates
              </span>
              <span className="font-mono text-[10px] uppercase">
                {transparentChips ? "On" : "Off"}
              </span>
            </button>
          </div>
        </Field>
      </div>
    </Popover>
  );
}

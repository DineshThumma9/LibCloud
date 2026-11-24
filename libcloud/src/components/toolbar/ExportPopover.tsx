import { Download, FileText, Image, Link as LinkIcon, Share2 } from "lucide-react";
import type { ShareAction } from "../../hooks/useShare";
import type { CanvasSize, Preset } from "../../lib/presets";
import { Popover } from "../Popover";

type ExportPopoverProps = {
  open: boolean;
  preset: Preset;
  size: CanvasSize;
  username: string;
  shareMarkdown?: string | null;
  onToggle: () => void;
  onClose: () => void;
  onShare: (action: ShareAction) => void;
};

export function ExportPopover({
  open,
  preset,
  size,
  username,
  shareMarkdown,
  onToggle,
  onClose,
  onShare,
}: ExportPopoverProps) {
  const runShare = (action: ShareAction) => {
    if (action === "svg" || action === "png") {
      onClose();
    }
    onShare(action);
  };

  return (
    <Popover
      title="Export & share"
      trigger={<Share2 className="h-4 w-4" />}
      open={open}
      onToggle={onToggle}
      onClose={onClose}
      width="w-72"
    >
      <div className="space-y-3">
        <div className="rounded-md border border-line bg-canvas/60 px-3 py-2">
          <div className="flex items-center justify-between gap-2">
            <p className="text-sm font-semibold text-ink">
              {preset.label} · {size.label}
            </p>
            <div className="flex items-center gap-1" aria-hidden="true">
              {[preset.tokens.canvas, preset.tokens.surface, preset.tokens.accent].map(
                (color) => (
                  <span
                    key={color}
                    className="h-3 w-3 rounded-full border border-line"
                    style={{ background: color }}
                  />
                )
              )}
            </div>
          </div>
          <p className="mt-0.5 font-mono text-[11px] text-muted">
            {size.width}×{size.height}
          </p>
        </div>

        <button
          type="button"
          onClick={() => runShare("readme")}
          className="flex w-full items-center gap-2 rounded-lg bg-accent px-3 py-2 text-sm font-semibold text-accent-ink transition hover:opacity-90 cursor-pointer"
        >
          <FileText className="h-4 w-4" />
          Copy README Markdown
        </button>
        <button
          type="button"
          onClick={() => runShare("link")}
          className="flex w-full items-center gap-2 rounded-lg border border-line bg-canvas px-3 py-2 text-sm text-ink transition hover:border-accent/60 cursor-pointer"
        >
          <LinkIcon className="h-4 w-4" />
          Copy link
        </button>

        <div className="grid grid-cols-2 gap-1.5">
          <button
            type="button"
            onClick={() => runShare("svg")}
            className="flex items-center justify-center gap-1.5 rounded-lg border border-line bg-canvas px-2 py-2 text-xs text-ink transition hover:border-accent/60 cursor-pointer"
          >
            <Download className="h-3.5 w-3.5" />
            Download SVG
          </button>
          <button
            type="button"
            onClick={() => runShare("png")}
            className="flex items-center justify-center gap-1.5 rounded-lg border border-line bg-canvas px-2 py-2 text-xs text-ink transition hover:border-accent/60 cursor-pointer"
          >
            <Image className="h-3.5 w-3.5" />
            Download PNG
          </button>
        </div>

        <div className="rounded-md border border-line bg-canvas/60 px-2.5 py-2">
          <div className="mb-1 flex items-center justify-between">
            <p className="text-[10px] font-semibold uppercase tracking-wider text-muted">
              {shareMarkdown ? "README Markdown" : "README Markdown (Example)"}
            </p>
            {shareMarkdown ? (
              <span className="text-[9px] font-medium text-emerald-500">
                Live link
              </span>
            ) : (
              <span className="text-[9px] text-muted italic">
                Example placeholder
              </span>
            )}
          </div>
          <code className="block break-all font-mono text-[10px] leading-snug text-ink/80 select-all">
            {shareMarkdown ||
              `[![${username.trim() ? `@${username.trim()}'s Tech Stack` : "My Tech Stack"}](${
                typeof window !== "undefined" && window.location.origin
                  ? window.location.origin
                  : "https://<your-domain>"
              }/s/<share_id>/cloud.svg)](${
                typeof window !== "undefined" && window.location.origin
                  ? window.location.origin
                  : "https://<your-domain>"
              }/s/<share_id>)`}
          </code>
          {!shareMarkdown && (
            <p className="mt-1 text-[9px] leading-tight text-muted/70">
              Click &ldquo;Copy README Markdown&rdquo; to generate a live share URL.
            </p>
          )}
        </div>

        <p className="text-[10px] leading-snug text-muted">
          Copy link and README create a snapshot of this cloud. Downloads use the
          selected preset and size.
        </p>
      </div>
    </Popover>
  );
}

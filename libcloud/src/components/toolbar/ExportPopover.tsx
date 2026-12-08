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

  const origin =
    typeof window !== "undefined" && window.location.origin
      ? window.location.origin
      : "https://<your-domain>";
  const exampleTitle = username.trim()
    ? `@${username.trim()}'s Tech Stack`
    : "My Tech Stack";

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


        <p className="text-[10px] leading-snug text-muted">
          Share links snapshot this layout once. Switch themes or sizes by
          editing the <span className="font-mono">theme</span>/
          <span className="font-mono">size</span> query parameters.
        </p>
      </div>
    </Popover>
  );
}

import { Check, Copy, Download, FileText, Image, Link as LinkIcon, LoaderCircle, Share2 } from "lucide-react";
import type { ShareAction, ShareResult } from "../../hooks/useShare";
import type { CanvasSize, Preset } from "../../lib/presets";
import { Popover } from "../Popover";

type ExportPopoverProps = {
  open: boolean;
  preset: Preset;
  size: CanvasSize;
  shareResult: ShareResult | null;
  busyAction: ShareAction | null;
  blockedReason: string;
  partialResults: boolean;
  copyResult: () => void;
  onToggle: () => void;
  onClose: () => void;
  onShare: (action: ShareAction) => void;
};

const disabledClass = "disabled:cursor-not-allowed disabled:opacity-45";

export function ExportPopover({
  open,
  preset,
  size,
  shareResult,
  busyAction,
  blockedReason,
  partialResults,
  copyResult,
  onToggle,
  onClose,
  onShare,
}: ExportPopoverProps) {
  const disabled = Boolean(blockedReason || busyAction);

  return (
    <Popover
      title="Export & share"
      trigger={<Share2 className="h-4 w-4" />}
      open={open}
      onToggle={onToggle}
      onClose={onClose}
      width="w-80"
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

        {blockedReason ? (
          <p className="rounded-md border border-line bg-canvas px-3 py-2 text-xs leading-relaxed text-muted" role="status">
            {blockedReason}
          </p>
        ) : partialResults ? (
          <p className="rounded-md border border-line bg-canvas px-3 py-2 text-xs leading-relaxed text-muted" role="status">
            Exports will contain the results collected so far.
          </p>
        ) : null}

        <button
          type="button"
          disabled={disabled}
          onClick={() => onShare("readme")}
          className={`flex w-full items-center gap-2 rounded-lg bg-accent px-3 py-2 text-sm font-semibold text-accent-ink transition enabled:hover:opacity-90 cursor-pointer ${disabledClass}`}
        >
          {busyAction === "readme" ? <LoaderCircle className="h-4 w-4 animate-spin" /> : <FileText className="h-4 w-4" />}
          {busyAction === "readme" ? "Preparing Markdown…" : "Copy README Markdown"}
        </button>
        <button
          type="button"
          disabled={disabled}
          onClick={() => onShare("link")}
          className={`flex w-full items-center gap-2 rounded-lg border border-line bg-canvas px-3 py-2 text-sm text-ink transition enabled:hover:border-accent/60 cursor-pointer ${disabledClass}`}
        >
          {busyAction === "link" ? <LoaderCircle className="h-4 w-4 animate-spin" /> : <LinkIcon className="h-4 w-4" />}
          {busyAction === "link" ? "Creating link…" : "Copy link"}
        </button>

        <div className="grid grid-cols-2 gap-1.5">
          <button
            type="button"
            disabled={disabled}
            onClick={() => onShare("svg")}
            className={`flex min-h-10 items-center justify-center gap-1.5 rounded-lg border border-line bg-canvas px-2 py-2 text-xs text-ink transition enabled:hover:border-accent/60 cursor-pointer ${disabledClass}`}
          >
            {busyAction === "svg" ? <LoaderCircle className="h-3.5 w-3.5 animate-spin" /> : <Download className="h-3.5 w-3.5" />}
            Download SVG
          </button>
          <button
            type="button"
            disabled={disabled}
            onClick={() => onShare("png")}
            className={`flex min-h-10 items-center justify-center gap-1.5 rounded-lg border border-line bg-canvas px-2 py-2 text-xs text-ink transition enabled:hover:border-accent/60 cursor-pointer ${disabledClass}`}
          >
            {busyAction === "png" ? <LoaderCircle className="h-3.5 w-3.5 animate-spin" /> : <Image className="h-3.5 w-3.5" />}
            Download PNG
          </button>
        </div>

        {shareResult && (
          <div className="space-y-2 border-t border-line pt-3">
            <div className="flex items-center justify-between gap-2">
              <div className="min-w-0">
                <label htmlFor="share-output" className="block text-xs font-semibold text-ink">
                  {shareResult.kind === "readme" ? "README Markdown" : "Share link"}
                </label>
                <p className="mt-0.5 truncate text-[10px] text-muted">{shareResult.snapshot}</p>
              </div>
              <button
                type="button"
                disabled={Boolean(busyAction)}
                onClick={copyResult}
                className={`flex shrink-0 items-center gap-1 rounded-md border border-line bg-canvas px-2 py-1.5 text-xs font-medium text-ink enabled:hover:border-accent/60 cursor-pointer ${disabledClass}`}
              >
                {shareResult.copied ? <Check className="size-3.5 text-accent" /> : <Copy className="size-3.5" />}
                {shareResult.copied ? "Copied" : "Copy"}
              </button>
            </div>
            <textarea
              id="share-output"
              readOnly
              rows={shareResult.kind === "readme" ? 4 : 2}
              value={shareResult.text}
              onFocus={(event) => event.currentTarget.select()}
              className="block w-full resize-y rounded-md border border-line bg-canvas px-2.5 py-2 font-mono text-[11px] leading-relaxed text-ink outline-none focus:border-accent"
            />
            {!shareResult.copied && (
              <p className="text-[10px] leading-snug text-muted">Click Copy or select the text to copy manually.</p>
            )}
          </div>
        )}

        <p className="text-[10px] leading-snug text-muted">
          Share links save a fixed layout. The page supports switching themes and sizes.
        </p>
      </div>
    </Popover>
  );
}

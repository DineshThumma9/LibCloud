import { useEffect, useRef } from "react";
import { ChevronDown, ChevronUp, Hash } from "lucide-react";
import { GithubIcon } from "../GithubIcon";

const inputClass =
  "w-full rounded-lg border border-line bg-canvas px-3 py-2 text-sm text-ink placeholder:text-muted/70 outline-none transition focus:border-accent";

type ScanControlsProps = {
  username: string;
  maxCount: string;
  scanAll: boolean;
  onScanAllChange: (value: boolean) => void;
  isLoading: boolean;
  isExporting: boolean;
  onUsernameChange: (value: string) => void;
  onMaxCountChange: (value: string) => void;
  onGenerate: () => void;
  onAbort: () => void;
};

export function ScanControls({
  username,
  maxCount,
  scanAll,
  onScanAllChange,
  isLoading,
  isExporting,
  onUsernameChange,
  onMaxCountChange,
  onGenerate,
  onAbort,
}: ScanControlsProps) {
  const maxCountRef = useRef(maxCount);
  const timerRef = useRef<number | null>(null);

  useEffect(() => {
    maxCountRef.current = maxCount;
  }, [maxCount]);

  const clearTimer = () => {
    if (timerRef.current !== null) {
      window.clearTimeout(timerRef.current);
      window.clearInterval(timerRef.current);
      timerRef.current = null;
    }
  };

  useEffect(() => {
    return () => clearTimer();
  }, []);

  const applyStep = (direction: 1 | -1, step = 10) => {
    const parsed = parseInt(maxCountRef.current, 10);
    const base = Number.isNaN(parsed) ? 100 : parsed;
    const next = Math.min(500, Math.max(1, base + direction * step));
    onMaxCountChange(String(next));
  };

  const startStepping = (direction: 1 | -1, step = 10) => {
    clearTimer();
    applyStep(direction, step);
    timerRef.current = window.setTimeout(() => {
      timerRef.current = window.setInterval(() => {
        applyStep(direction, step);
      }, 65);
    }, 320);
  };

  return (
    <div className="grid w-full grid-cols-[minmax(0,1fr)_auto] items-center gap-2 sm:contents">
      <div className="relative col-start-1 row-start-1 flex min-w-0 items-center sm:w-56">
        <GithubIcon className="pointer-events-none absolute left-3 h-4 w-4 text-muted" />
        <input
          className={`${inputClass} h-9 pl-9`}
          placeholder="GitHub username"
          disabled={isLoading || isExporting}
          value={username}
          onChange={(e) => onUsernameChange(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && onGenerate()}
          aria-label="GitHub username"
        />
      </div>

      <div className="group relative col-start-1 row-start-2 flex h-9 items-center justify-self-start rounded-lg border border-line bg-canvas p-0.5 text-xs font-medium" role="group" aria-label="Repository scan scope" aria-describedby="repo-scope-hint">
        {[
          { all: false, label: "300 recent" },
          { all: true, label: "All repos" },
        ].map(({ all, label }) => (
          <button
            key={label}
            type="button"
            aria-pressed={scanAll === all}
            disabled={isLoading || isExporting}
            onClick={() => onScanAllChange(all)}
            className={`h-full rounded-md px-2.5 transition enabled:cursor-pointer disabled:opacity-60 ${scanAll === all ? "bg-accent/10 font-semibold text-accent" : "text-muted hover:text-ink"}`}
          >
            {label}
          </button>
        ))}
        <div id="repo-scope-hint" role="tooltip" className="pointer-events-none absolute left-0 top-full z-40 mt-2 w-64 rounded-lg border border-line bg-surface p-3 text-xs leading-relaxed text-ink shadow-lg opacity-0 transition-opacity group-hover:opacity-100 group-focus-within:opacity-100">
          By default, we scan up to the 300 most recently pushed repositories. Choose All repos to scan the full repository history. Full scans can take longer.
        </div>
      </div>

      <button
        type="button"
        className={`col-start-2 row-start-1 h-9 min-w-[112px] rounded-lg px-4 font-semibold shadow-sm transition cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed ${
          isLoading
            ? "bg-rose-600 text-white hover:bg-rose-500"
            : "bg-accent text-accent-ink hover:opacity-90"
        }`}
        disabled={!isLoading && isExporting}
        onClick={isLoading ? onAbort : onGenerate}
      >
        {isLoading ? "Stop" : "Generate cloud"}
      </button>

      <span className="mx-1 hidden h-6 w-px bg-line sm:block" aria-hidden="true" />

      <div
        className="group relative col-start-2 row-start-2 flex h-9 items-center justify-self-end rounded-lg border border-line bg-canvas transition focus-within:border-accent hover:border-accent/60"
        title="Max logos (1–500)"
      >
        <Hash className="pointer-events-none ml-2.5 h-3.5 w-3.5 shrink-0 text-muted" aria-hidden="true" />
        <input
          type="number"
          min={1}
          max={500}
          className="h-full w-14 bg-transparent px-1 text-center font-mono text-sm text-ink outline-none [appearance:textfield] [&::-webkit-inner-spin-button]:appearance-none [&::-webkit-outer-spin-button]:appearance-none"
          placeholder="100"
          value={maxCount}
          onChange={(e) => onMaxCountChange(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") onGenerate();
            if (e.key === "ArrowUp") {
              e.preventDefault();
              applyStep(1, e.shiftKey ? 50 : 10);
            }
            if (e.key === "ArrowDown") {
              e.preventDefault();
              applyStep(-1, e.shiftKey ? 50 : 10);
            }
          }}
          aria-label="Max logos"
        />
        <div className="flex h-full w-5.5 flex-col border-l border-line/60">
          <button
            type="button"
            className="group/inc flex h-1/2 w-full items-center justify-center rounded-tr-[7px] text-muted transition hover:bg-surface hover:text-accent active:scale-95 cursor-pointer"
            onMouseDown={(e) => {
              if (e.button !== 0) return;
              startStepping(1, e.shiftKey ? 50 : 10);
            }}
            onMouseUp={clearTimer}
            onMouseLeave={clearTimer}
            onTouchStart={() => startStepping(1, 10)}
            onTouchEnd={clearTimer}
            onTouchCancel={clearTimer}
            tabIndex={-1}
            aria-label="Increase max logos"
            title="Increase (+10, Shift+Click for +50)"
          >
            <ChevronUp className="h-3 w-3 stroke-[2.25] transition-colors group-hover/inc:text-accent" />
          </button>
          <button
            type="button"
            className="group/dec flex h-1/2 w-full items-center justify-center rounded-br-[7px] border-t border-line/60 text-muted transition hover:bg-surface hover:text-accent active:scale-95 cursor-pointer"
            onMouseDown={(e) => {
              if (e.button !== 0) return;
              startStepping(-1, e.shiftKey ? 50 : 10);
            }}
            onMouseUp={clearTimer}
            onMouseLeave={clearTimer}
            onTouchStart={() => startStepping(-1, 10)}
            onTouchEnd={clearTimer}
            onTouchCancel={clearTimer}
            tabIndex={-1}
            aria-label="Decrease max logos"
            title="Decrease (-10, Shift+Click for -50)"
          >
            <ChevronDown className="h-3 w-3 stroke-[2.25] transition-colors group-hover/dec:text-accent" />
          </button>
        </div>
      </div>
    </div>
  );
}

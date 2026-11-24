import { Hash } from "lucide-react";
import { GithubIcon } from "../GithubIcon";

const inputClass =
  "w-full rounded-lg border border-line bg-canvas px-3 py-2 text-sm text-ink placeholder:text-muted/70 outline-none transition focus:border-accent";

const fieldClass =
  "h-9 rounded-lg border border-line bg-canvas px-2.5 text-sm text-ink outline-none transition focus:border-accent";

type ScanControlsProps = {
  username: string;
  maxCount: string;
  isLoading: boolean;
  onUsernameChange: (value: string) => void;
  onMaxCountChange: (value: string) => void;
  onGenerate: () => void;
  onAbort: () => void;
};

export function ScanControls({
  username,
  maxCount,
  isLoading,
  onUsernameChange,
  onMaxCountChange,
  onGenerate,
  onAbort,
}: ScanControlsProps) {
  return (
    <>
      <div className="relative flex w-56 items-center">
        <GithubIcon className="pointer-events-none absolute left-3 h-4 w-4 text-muted" />
        <input
          className={`${inputClass} h-9 pl-9`}
          placeholder="GitHub username"
          value={username}
          onChange={(e) => onUsernameChange(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && onGenerate()}
          aria-label="GitHub username"
        />
      </div>

      <button
        type="button"
        className={`h-9 min-w-[120px] rounded-lg px-4 font-semibold shadow-sm transition cursor-pointer ${
          isLoading
            ? "bg-rose-600 text-white hover:bg-rose-500"
            : "bg-accent text-accent-ink hover:opacity-90"
        }`}
        onClick={isLoading ? onAbort : onGenerate}
      >
        {isLoading ? "Stop" : "Generate cloud"}
      </button>

      <span className="mx-1 hidden h-6 w-px bg-line sm:block" aria-hidden="true" />

      <div className="relative flex items-center">
        <Hash className="pointer-events-none absolute left-2.5 h-3.5 w-3.5 text-muted" />
        <input
          type="number"
          min={1}
          max={500}
          className={`${fieldClass} w-24 pl-8 text-center font-mono`}
          placeholder="100"
          title="Max logos (1–500)"
          value={maxCount}
          onChange={(e) => onMaxCountChange(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && onGenerate()}
          aria-label="Max logos"
        />
      </div>
    </>
  );
}

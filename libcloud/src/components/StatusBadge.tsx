import { useCloudStore } from "../state";

type StatusBadgeProps = {
  text: string;
  variant?: "center" | "floating";
};

export function StatusBadge({ text, variant = "floating" }: StatusBadgeProps) {
  const center = variant === "center";
  const progress = useCloudStore((s) => s.progress);
  const totalIcons = progress.totalIcons;
  const resolvedIcons = progress.resolvedIcons;
  const failedIcons = progress.failedIcons;
  const hasIcons = totalIcons > 0;
  const percent = progress.percent;

  // Derive a user-friendly headline
  let title = text || "Scanning repositories...";
  if (progress.phase === "discovering") {
    title = progress.username
      ? `Connecting to GitHub for @${progress.username}...`
      : "Discovering repositories...";
  } else if (progress.phase === "scanning" && progress.totalRepos > 0) {
    title = `Scanning repositories (${progress.scannedRepos} / ${progress.totalRepos})`;
  } else if (progress.phase === "resolving") {
    title = `Resolving icons (${resolvedIcons} / ${totalIcons})`;
  } else if (progress.phase === "complete") {
    title = `Scan complete · ${resolvedIcons} icons resolved`;
  }

  // Calculate resolution completion
  const processedCount = resolvedIcons + failedIcons;
  const iconPercent = hasIcons
    ? Math.round((processedCount / totalIcons) * 100)
    : 0;

  return (
    <div
      className={
        center
          ? "w-full max-w-md px-4"
          : "pointer-events-none absolute bottom-6 left-1/2 z-20 -translate-x-1/2 w-full max-w-lg px-4"
      }
    >
      <div
        className={`${
          center ? "p-5 gap-3" : "px-4 py-3 gap-2.5 shadow-lg backdrop-blur-md"
        } flex flex-col select-none rounded-xl border border-line bg-surface/95 text-ink transition-all duration-200`}
      >
        {/* Header row: indicator, title, and icon resolution stats */}
        <div className="flex items-center justify-between gap-3 text-xs">
          <div className="flex items-center gap-2 min-w-0">
            <span className="relative flex h-2 w-2 shrink-0">
              {progress.phase !== "complete" && (
                <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-accent opacity-75" />
              )}
              <span className="relative inline-flex h-2 w-2 rounded-full bg-accent" />
            </span>
            <span className="font-mono font-medium truncate">{title}</span>
          </div>

          {hasIcons && (
            <span className="font-mono text-muted text-[11px] shrink-0 tracking-tight">
              {resolvedIcons}/{totalIcons} icons ({iconPercent}%)
            </span>
          )}
        </div>

        {/* Minimal Theme-Synced Progress Bar */}
        <div className="relative h-1.5 w-full overflow-hidden rounded-full bg-line/60">
          <div
            className="h-full bg-accent rounded-full transition-all duration-300 ease-out"
            style={{ width: `${Math.max(4, Math.min(100, percent))}%` }}
          />
        </div>

        {/* Activity subtext: clean status ticker and repo progress */}
        {text && text !== title && (
          <div className="flex items-center justify-between text-[11px] font-mono text-muted truncate">
            <span className="truncate">{text}</span>
            {progress.totalRepos > 0 && progress.phase === "scanning" && (
              <span className="shrink-0 ml-2">
                {Math.round((progress.scannedRepos / progress.totalRepos) * 100)}% repos
              </span>
            )}
          </div>
        )}
      </div>
    </div>
  );
}

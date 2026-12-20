import { GithubIcon } from "../GithubIcon";

export function GitHubConnectButton({ label, onClick }: { label: string; onClick: () => void }) {
  return (
    <button
      type="button"
      onClick={onClick}
      title={`Manage GitHub access (${label})`}
      aria-label={`Manage GitHub access (${label})`}
      className="inline-flex h-9 w-9 flex-none cursor-pointer items-center justify-center gap-2 rounded-lg border border-line bg-surface px-0 text-xs font-medium text-ink shadow-sm transition hover:border-accent/60 sm:w-auto sm:px-3"
    >
      <GithubIcon className="h-4 w-4 shrink-0" />
      <span className="hidden sm:inline">{label}</span>
    </button>
  );
}

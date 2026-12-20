import { GithubIcon } from "../GithubIcon";

export function GitHubConnectButton({ label, onClick }: { label: string; onClick: () => void }) {
  return (
    <button
      type="button"
      onClick={onClick}
      title="Manage GitHub access and use your own API quota"
      className="inline-flex h-9 cursor-pointer items-center gap-2 rounded-lg border border-line bg-surface px-3 text-xs font-medium text-ink shadow-sm transition hover:border-accent/60 max-sm:flex-1 max-sm:justify-center"
    >
      <GithubIcon className="h-4 w-4 shrink-0" />
      <span>{label}</span>
    </button>
  );
}

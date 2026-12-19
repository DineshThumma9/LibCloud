import { useEffect, useRef, useState } from "react";
import { AlertCircle, KeyRound, X } from "lucide-react";
import { toast } from "sonner";
import { disconnectOAuth, type OAuthStatus } from "../api";
import { GithubIcon } from "./GithubIcon";

type Props = {
  oauth: OAuthStatus;
  token: string;
  rateLimited: boolean;
  isLoading: boolean;
  onClose: () => void;
  onDisconnect: () => void;
  onConnect: () => void;
  onApply: (token: string, retry: boolean) => void;
};

export function GitHubAccessDialog({ oauth, token, rateLimited, isLoading, onClose, onDisconnect, onConnect, onApply }: Props) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const [draft, setDraft] = useState(token);
  const [disconnecting, setDisconnecting] = useState(false);
  const personalAccess = Boolean(token.trim() || oauth.connected);

  useEffect(() => {
    dialogRef.current?.showModal();
  }, []);

  const handleDisconnect = async () => {
    setDisconnecting(true);
    try {
      await disconnectOAuth();
      onDisconnect();
    } catch {
      toast.error("Could not disconnect GitHub. Try again.");
    } finally {
      setDisconnecting(false);
    }
  };

  return (
    <dialog
      ref={dialogRef}
      onCancel={onClose}
      onClick={(event) => { if (event.target === event.currentTarget) onClose(); }}
      aria-labelledby="github-access-title"
      aria-describedby="github-access-description"
      className="fixed inset-0 m-auto w-[calc(100%-2rem)] max-w-md max-h-[calc(100dvh-2rem)] overflow-y-auto rounded-2xl border border-line bg-surface p-0 text-ink shadow-2xl backdrop:bg-black/45 backdrop:backdrop-blur-[2px]"
    >
      <div className="p-5 sm:p-6">
        <div className="mb-4 flex items-start justify-between gap-3">
          <span className="flex size-10 items-center justify-center rounded-xl border border-line bg-canvas text-accent">
            {rateLimited ? <AlertCircle className="size-5" /> : <GithubIcon className="size-5" />}
          </span>
          <button type="button" aria-label="Close dialog" onClick={onClose} className="rounded-md p-1.5 text-muted hover:bg-canvas hover:text-ink cursor-pointer">
            <X className="size-5" />
          </button>
        </div>
        <h2 id="github-access-title" className="text-xl font-semibold tracking-tight">
          {rateLimited ? "GitHub rate limit reached" : "GitHub access"}
        </h2>
        <p id="github-access-description" className="mt-2 text-sm leading-relaxed text-muted">
          {rateLimited
            ? personalAccess
              ? "GitHub has limited requests for your current credentials. Try again after your account’s quota resets."
              : `Many users share our GitHub API quota, and GitHub has temporarily limited requests. ${oauth.enabled ? "Connect your account or add" : "Add"} a personal access token to use your own quota.`
            : "Use your own GitHub API quota for faster repository and logo scans, especially when scanning all repositories."}
        </p>

        {oauth.enabled && (
          <div className="mt-5 flex items-center justify-between gap-3 rounded-xl border border-line bg-canvas p-3">
            <div className="flex min-w-0 items-center gap-3">
              <GithubIcon className="size-5 shrink-0" />
              <div>
                <p className="text-sm font-medium">{oauth.connected ? "GitHub connected" : "Connect GitHub"}</p>
                <p className="mt-0.5 text-xs text-muted">{oauth.connected ? "Your account's API quota" : "Enable dependency graph scans"}</p>
              </div>
            </div>
            {oauth.connected ? (
              <button type="button" disabled={disconnecting || isLoading} onClick={handleDisconnect} className="rounded-lg border border-line bg-surface px-3 py-2 text-xs font-medium cursor-pointer disabled:opacity-50">Disconnect</button>
            ) : (
              <a href="/api/auth/github/login" onClick={onConnect} className="rounded-lg bg-ink px-3 py-2 text-xs font-semibold text-surface">Connect</a>
            )}
          </div>
        )}

        {oauth.enabled && (
          <p className="mt-2 text-xs leading-relaxed text-muted">
            GitHub requests public repository access, including write permissions. LibCloud uses it to read dependency manifests. Reconnect an existing account to enable the faster scan path.
          </p>
        )}

        <form className="mt-5 space-y-3" onSubmit={(event) => { event.preventDefault(); onApply(draft.trim(), rateLimited); }}>
          <div className="flex items-center justify-between">
            <label htmlFor="github-pat" className="block text-sm font-medium">Personal access token</label>
            {draft && <button type="button" onClick={() => setDraft("")} className="text-xs font-medium text-muted hover:text-ink cursor-pointer">Clear</button>}
          </div>
          <div className="relative">
            <KeyRound className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted" />
            <input
              id="github-pat"
              type="password"
              autoComplete="off"
              spellCheck={false}
              placeholder="Paste your GitHub token"
              value={draft}
              onChange={(event) => setDraft(event.target.value)}
              className="w-full rounded-lg border border-line bg-canvas py-2.5 pl-9 pr-3 text-sm outline-none focus:border-accent"
            />
          </div>
          <p className="text-xs leading-relaxed text-muted">
            A classic token with public_repo enables dependency graph scans. Your token is kept in memory for this tab and takes priority over connected GitHub access. <a href="https://github.com/settings/tokens" target="_blank" rel="noreferrer" className="font-medium text-accent underline underline-offset-2">Create a token</a>.
          </p>
          <div className="flex items-center justify-end gap-2 border-t border-line pt-4">
            <button type="button" onClick={onClose} className="rounded-lg px-3 py-2 text-sm text-muted hover:text-ink cursor-pointer">{rateLimited ? "Try later" : "Cancel"}</button>
            <button type="submit" disabled={isLoading || (rateLimited && !draft.trim() && !oauth.connected)} className="rounded-lg bg-accent px-4 py-2 text-sm font-semibold text-accent-ink hover:opacity-90 cursor-pointer disabled:opacity-50">
              {rateLimited ? "Save and retry" : "Save access"}
            </button>
          </div>
        </form>
      </div>
    </dialog>
  );
}

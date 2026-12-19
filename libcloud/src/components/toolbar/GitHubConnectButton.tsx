import { useEffect, useState } from "react";
import { disconnectOAuth, getOAuthStatus, type OAuthStatus } from "../../api";
import { GithubIcon } from "../GithubIcon";

const buttonClass =
  "inline-flex h-9 items-center gap-2 rounded-lg border border-white/15 bg-[#0d1117] px-3 text-xs font-medium text-white shadow-sm transition hover:bg-[#161b22] cursor-pointer";

const tooltipClass =
  "pointer-events-none absolute top-full right-0 z-30 mt-2 whitespace-nowrap rounded-md border border-line bg-surface px-2.5 py-1.5 text-[11px] font-medium text-ink shadow-lg opacity-0 transition-opacity duration-150 group-hover:opacity-100 group-focus-within:opacity-100";

export function GitHubConnectButton() {
  const [oauth, setOauth] = useState<OAuthStatus>({
    enabled: false,
    connected: false,
  });
  const [disconnecting, setDisconnecting] = useState(false);

  useEffect(() => {
    let active = true;
    getOAuthStatus().then((status) => {
      if (active) setOauth(status);
    });
    return () => {
      active = false;
    };
  }, []);

  if (!oauth.enabled) return null;

  const handleDisconnect = async () => {
    setDisconnecting(true);
    try {
      await disconnectOAuth();
      setOauth((prev) => ({ ...prev, connected: false }));
    } finally {
      setDisconnecting(false);
    }
  };

  if (oauth.connected) {
    return (
      <div className="group relative">
        <button
          type="button"
          onClick={handleDisconnect}
          disabled={disconnecting}
          className={`${buttonClass} disabled:opacity-60`}
          aria-label="GitHub connected, click to disconnect"
        >
          <GithubIcon className="h-4 w-4 shrink-0" />
          <span>{disconnecting ? "..." : "Connected"}</span>
        </button>
        <div role="tooltip" className={tooltipClass}>
          Using your GitHub quota · Click to disconnect
        </div>
      </div>
    );
  }

  return (
    <div className="group relative">
      <a
        href="/api/auth/github/login"
        className={buttonClass}
        aria-label="Connect to GitHub for better rate limits"
      >
        <GithubIcon className="h-4 w-4 shrink-0" />
        <span>Connect</span>
      </a>
      <div role="tooltip" className={tooltipClass}>
        Connect to GitHub for better rate limits &amp; private repos (5,000/hr)
      </div>
    </div>
  );
}

import type { Logo } from "../schemas";

export interface ScanProgress {
  phase: "idle" | "discovering" | "scanning" | "resolving" | "complete";
  username: string;
  totalRepos: number;
  scannedRepos: number;
  currentRepo: string;
  totalIcons: number;
  resolvedIcons: number;
  failedIcons: number;
  percent: number;
}

export function calculateProgress(
  phase: ScanProgress["phase"],
  totalRepos: number,
  scannedRepos: number,
  totalIcons: number,
  resolvedIcons: number,
  failedIcons: number
): number {
  if (phase === "complete") return 100;
  if (phase === "idle") return 0;
  if (phase === "discovering") return 5;

  const repoRatio = totalRepos > 0 ? Math.min(1, scannedRepos / totalRepos) : 0;
  const processedIcons = resolvedIcons + failedIcons;
  const iconRatio = totalIcons > 0 ? Math.min(1, processedIcons / totalIcons) : 0;

  if (totalRepos > 0 && totalIcons > 0) {
    const p = Math.round(repoRatio * 35 + iconRatio * 65);
    return Math.min(99, Math.max(8, p));
  } else if (totalRepos > 0) {
    const p = Math.round(repoRatio * 50);
    return Math.min(50, Math.max(8, p));
  } else if (totalIcons > 0) {
    const p = Math.round(iconRatio * 95);
    return Math.min(99, Math.max(8, p));
  }
  return 10;
}

export type EventContext = {
  nextLogos: Map<string, Logo>;
  nextProgress: ScanProgress;
};

export type EventHandler = (data: any, ctx: EventContext) => void;

const handleJobAccepted: EventHandler = (data, { nextProgress }) => {
  nextProgress.phase = "discovering";
  if (data?.username) nextProgress.username = data.username;
};

const handleReposDiscovered: EventHandler = (data, { nextProgress }) => {
  nextProgress.phase = "scanning";
  if (data?.total_repos) nextProgress.totalRepos = Number(data.total_repos);
  if (data?.username) nextProgress.username = data.username;
};

const handleRepoPage: EventHandler = (data, { nextProgress }) => {
  if (!nextProgress.totalRepos && data?.total_repos && Number(data.total_repos) < 2000) {
    nextProgress.totalRepos = Number(data.total_repos);
  }
};

const handleRepoListed: EventHandler = (data, { nextProgress }) => {
  if (data?.total) {
    nextProgress.totalRepos = Number(data.total);
  }
};

const handleRepoScanStart: EventHandler = (data, { nextProgress }) => {
  nextProgress.phase = "scanning";
  if (data?.repo) nextProgress.currentRepo = data.repo;
  if (data?.total && Number(data.total) > nextProgress.totalRepos) {
    nextProgress.totalRepos = Number(data.total);
  }
};

const handleRepoScanDone: EventHandler = (_data, { nextProgress }) => {
  const next = nextProgress.scannedRepos + 1;
  nextProgress.scannedRepos =
    nextProgress.totalRepos > 0 ? Math.min(nextProgress.totalRepos, next) : next;
  if (nextProgress.scannedRepos >= nextProgress.totalRepos && nextProgress.totalRepos > 0) {
    nextProgress.phase = "resolving";
  } else {
    nextProgress.phase = "scanning";
  }
};

const handlePackageFound: EventHandler = (data, { nextLogos }) => {
  const pkgs = Array.isArray(data?.packages)
    ? data.packages
    : Object.values(data?.packages || {});

  for (const pkg of pkgs) {
    const slug = (pkg?.slug || pkg?.name || "").toLowerCase();
    if (!slug) continue;

    const doesExist = nextLogos.get(slug);
    if (doesExist) {
      nextLogos.set(slug, { ...doesExist, count: doesExist.count + (pkg.count || 1) });
    } else {
      nextLogos.set(slug, {
        id: `logo-${slug.replace(/[^a-z0-9]/g, "-")}`,
        slug,
        name: pkg.name || pkg.slug,
        count: pkg.count || 1,
        status: "placeholder",
      });
    }
  }
};

const handleIconResolved: EventHandler = (data, { nextLogos, nextProgress }) => {
  if (nextProgress.phase !== "complete") nextProgress.phase = "resolving";
  const slug = (data?.slug || data?.name || "").toLowerCase();
  if (!slug) return;

  const existing = nextLogos.get(slug);
  const iconLight = data?.icon_light || data?.icon;
  const iconDark = data?.icon_dark || data?.icon;

  if (existing) {
    nextLogos.set(slug, {
      ...existing,
      count: data?.count ? data.count : existing.count,
      icon: data.icon,
      icon_light: iconLight,
      icon_dark: iconDark,
      status: "resolved",
      ml_alias: data?.ml_alias || existing.ml_alias || "",
    });
  } else {
    nextLogos.set(slug, {
      id: `logo-${slug.replace(/[^a-z0-9]/g, "-")}`,
      slug,
      name: data?.name || data?.slug || slug,
      count: data?.count || 1,
      icon: data.icon,
      icon_light: iconLight,
      icon_dark: iconDark,
      status: "resolved",
      ml_alias: data?.ml_alias || "",
    });
  }
};

const handleIconFailed: EventHandler = (data, { nextLogos, nextProgress }) => {
  if (nextProgress.phase !== "complete") nextProgress.phase = "resolving";
  const slug = (data?.slug || data?.name || "").toLowerCase();
  if (!slug) return;

  const existing = nextLogos.get(slug);
  if (existing && existing.status !== "resolved") {
    nextLogos.set(slug, { ...existing, status: "failed" });
  }
};

const handleIconMerged: EventHandler = (data, { nextLogos }) => {
  const winnerSlug = (data?.winner_slug || data?.winner_name || "").toLowerCase();
  const absorbed = Array.isArray(data?.absorbed) ? data.absorbed : [];
  for (const item of absorbed) {
    const slug = (item?.slug || item?.name || "").toLowerCase();
    // Two canonical names can share one slug (Bun/bun): the absorbed entry
    // IS the winner's logo slot, only its count gets folded in below.
    if (slug && slug !== winnerSlug) nextLogos.delete(slug);
  }
  const winner = winnerSlug ? nextLogos.get(winnerSlug) : undefined;
  if (winner && data?.total_count) {
    nextLogos.set(winnerSlug, { ...winner, count: data.total_count });
  }
};

const handleDone: EventHandler = (_data, { nextProgress }) => {
  nextProgress.phase = "complete";
};

export const EVENT_HANDLERS: Record<string, EventHandler> = {
  "job.accepted": handleJobAccepted,
  "repos.discovered": handleReposDiscovered,
  "repo.discovered": handleReposDiscovered,
  "repo.page": handleRepoPage,
  "repos.page": handleRepoPage,
  "repo.listed": handleRepoListed,
  "repos.listed": handleRepoListed,
  "repo.scan.start": handleRepoScanStart,
  "repo.scan.done": handleRepoScanDone,
  "package.found": handlePackageFound,
  "packages.found": handlePackageFound,
  "icon.resolved": handleIconResolved,
  "icon.merged": handleIconMerged,
  "icon.failed": handleIconFailed,
  done: handleDone,
};

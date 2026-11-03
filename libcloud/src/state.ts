import { type Logo } from "./schemas";
import { create } from "zustand";

export interface ScanProgress {
  phase: "idle" | "discovering" | "scanning" | "resolving" | "complete";
  username: string;
  totalRepos: number;
  scannedRepos: number;
  currentRepo: string;
  totalIcons: number;      // Total unique technologies discovered to resolve
  resolvedIcons: number;   // Number of icons resolved
  failedIcons: number;     // Number of icons that couldn't be resolved
  percent: number;         // 0 - 100 overall progress
}

const initialProgress: ScanProgress = {
  phase: "idle",
  username: "",
  totalRepos: 0,
  scannedRepos: 0,
  currentRepo: "",
  totalIcons: 0,
  resolvedIcons: 0,
  failedIcons: 0,
  percent: 0,
};

function calculateProgress(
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

interface CloudState {
  logos: Map<string, Logo>;
  progress: ScanProgress;

  reset: () => void;
  handleEvent: (eventType: string, data: any) => void;
}

export const useCloudStore = create<CloudState>((set, get) => ({
  logos: new Map(),
  progress: { ...initialProgress },

  reset: () =>
    set({
      logos: new Map(),
      progress: { ...initialProgress },
    }),

  handleEvent: (eventType, data) => {
    const { logos, progress } = get();
    const nextLogos = new Map(logos);
    const nextProgress: ScanProgress = { ...progress };

    if (eventType === "job.accepted") {
      nextProgress.phase = "discovering";
      if (data?.username) nextProgress.username = data.username;
    } else if (eventType === "repos.discovered" || eventType === "repo.discovered") {
      nextProgress.phase = "scanning";
      if (data?.total_repos) nextProgress.totalRepos = Number(data.total_repos);
      if (data?.username) nextProgress.username = data.username;
    } else if (eventType === "repo.page" || eventType === "repos.page") {
      // Only fallback to repo.page if totalRepos was not already set by discovery
      if (!nextProgress.totalRepos && data?.total_repos && Number(data.total_repos) < 2000) {
        nextProgress.totalRepos = Number(data.total_repos);
      }
    } else if (eventType === "repo.listed" || eventType === "repos.listed") {
      if (data?.total) {
        nextProgress.totalRepos = Number(data.total);
      }
    } else if (eventType === "repo.scan.start") {
      nextProgress.phase = "scanning";
      if (data?.repo) nextProgress.currentRepo = data.repo;
      if (data?.index) {
        nextProgress.scannedRepos = Math.max(nextProgress.scannedRepos, Number(data.index) - 1);
      }
      if (data?.total && Number(data.total) > nextProgress.totalRepos) {
        nextProgress.totalRepos = Number(data.total);
      }
    } else if (eventType === "repo.scan.done") {
      nextProgress.phase = "scanning";
      if (data?.index) {
        nextProgress.scannedRepos = Math.max(nextProgress.scannedRepos, Number(data.index));
      } else {
        nextProgress.scannedRepos += 1;
      }
    } else if (eventType === "package.found" || eventType === "packages.found") {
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
    } else if (eventType === "icon.attempt" || eventType === "icons.attempted") {
      if (nextProgress.phase !== "scanning") {
        nextProgress.phase = "resolving";
      }
    } else if (eventType === "icon.resolved") {
      const slug = (data?.slug || data?.name || "").toLowerCase();
      if (slug) {
        const existing = nextLogos.get(slug);
        const iconLight = data?.icon_light || data?.icon;
        const iconDark = data?.icon_dark || data?.icon;

        if (existing) {
          nextLogos.set(slug, {
            ...existing,
            icon: data.icon,
            icon_light: iconLight,
            icon_dark: iconDark,
            status: "resolved",
          });
        } else {
          // Safety net: a resolution can arrive before its package.found event.
          nextLogos.set(slug, {
            id: `logo-${slug.replace(/[^a-z0-9]/g, "-")}`,
            slug,
            name: data?.name || data?.slug || slug,
            count: 1,
            icon: data.icon,
            icon_light: iconLight,
            icon_dark: iconDark,
            status: "resolved",
          });
        }
      }
    } else if (eventType === "icon.failed") {
      const slug = (data?.slug || data?.name || "").toLowerCase();
      if (slug) {
        const existing = nextLogos.get(slug);
        if (existing && existing.status !== "resolved") {
          nextLogos.set(slug, { ...existing, status: "failed" });
        }
      }
    } else if (eventType === "done") {
      nextProgress.phase = "complete";
    }

    // Update counts from nextLogos
    let resolvedCount = 0;
    let failedCount = 0;
    for (const logo of nextLogos.values()) {
      if (logo.status === "resolved") resolvedCount++;
      else if (logo.status === "failed") failedCount++;
    }

    nextProgress.totalIcons = nextLogos.size;
    nextProgress.resolvedIcons = resolvedCount;
    nextProgress.failedIcons = failedCount;

    // Transition to resolving phase if repos are scanned but icons are still resolving
    if (
      nextProgress.phase === "scanning" &&
      nextProgress.totalRepos > 0 &&
      nextProgress.scannedRepos >= nextProgress.totalRepos &&
      nextProgress.totalIcons > (resolvedCount + failedCount)
    ) {
      nextProgress.phase = "resolving";
    }

    nextProgress.percent = calculateProgress(
      nextProgress.phase,
      nextProgress.totalRepos,
      nextProgress.scannedRepos,
      nextProgress.totalIcons,
      nextProgress.resolvedIcons,
      nextProgress.failedIcons
    );

    set({ logos: nextLogos, progress: nextProgress });
  },
}));

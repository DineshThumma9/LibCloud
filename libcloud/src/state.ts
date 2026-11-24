import { create } from "zustand";
import type { Logo } from "./schemas";
import {
  calculateProgress,
  EVENT_HANDLERS,
  type ScanProgress,
} from "./state/eventHandlers";

export type { ScanProgress };
export { calculateProgress };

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

    const handler = EVENT_HANDLERS[eventType];
    if (handler) {
      handler(data, { nextLogos, nextProgress });
    }

    // Update derived counts and percentage
    let resolvedCount = 0;
    let failedCount = 0;
    for (const logo of nextLogos.values()) {
      if (logo.status === "resolved") resolvedCount++;
      else if (logo.status === "failed") failedCount++;
    }

    nextProgress.totalIcons = nextLogos.size;
    nextProgress.resolvedIcons = resolvedCount;
    nextProgress.failedIcons = failedCount;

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

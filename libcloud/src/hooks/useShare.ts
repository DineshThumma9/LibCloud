import { useCallback, useEffect, useRef, useState } from "react";
import type { RefObject } from "react";
import { toast } from "sonner";
import { createShare, shareImageUrl, sharePageUrl } from "../api";
import { copyDeferredText, copyText } from "../lib/clipboard";
import type { CanvasSize, ChipShape, Preset, SortId } from "../lib/presets";
import { buildScene, buildSvgString, svgToPngBlob } from "../lib/svgExport";
import type { Logo } from "../schemas";
import { prepareShareScene } from "../lib/shareScene";

export type ShareAction = "link" | "readme" | "svg" | "png";

export type ShareResult = {
  kind: "link" | "readme";
  text: string;
  snapshot: string;
  copied: boolean;
};

type UseShareArgs = {
  graphRef: RefObject<SVGSVGElement | null>;
  username: string;
  preset: Preset;
  size: CanvasSize;
  sort: SortId;
  maxLogos: number;
  chipShape: ChipShape;
  seed: string;
  logos: Logo[];
  blankIconIds: Set<string>;
  transparentChips: boolean;
  blockedReason: string;
};

type SavedShare = {
  shareId: string;
  layoutKey: string;
  base: string;
  username: string;
};

function downloadBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  // Some browsers need the URL to remain alive until the download starts.
  window.setTimeout(() => URL.revokeObjectURL(url), 1500);
}

function baseFromPageUrl(pageUrl: string): string {
  const absolute = new URL(pageUrl, window.location.origin);
  const index = absolute.href.lastIndexOf("/s/");
  if (index >= 0) return absolute.href.slice(0, index);
  return absolute.origin;
}

function resultLabel(kind: "readme" | "link") {
  return kind === "readme" ? "README Markdown" : "Share link";
}

function showCopyResult(result: ShareResult, base?: string) {
  const label = resultLabel(result.kind);
  if (!result.copied) {
    toast.info(`${label} ready`, {
      id: "share-toast",
      description: "Use Copy in the export panel, or select the text.",
    });
  } else if (result.kind === "readme" && base && !base.startsWith("https://")) {
    toast.warning("README Markdown copied", {
      id: "share-toast",
      description: "Use a public HTTPS deployment for GitHub README embeds.",
    });
  } else {
    toast.success(`${label} copied`, { id: "share-toast" });
  }
}

export function useShare({
  graphRef,
  username,
  preset,
  size,
  sort,
  maxLogos,
  chipShape,
  seed,
  logos,
  blankIconIds,
  transparentChips,
  blockedReason,
}: UseShareArgs) {
  const [shareResult, setShareResult] = useState<ShareResult | null>(null);
  const [busyAction, setBusyAction] = useState<ShareAction | null>(null);
  const busyRef = useRef(false);
  const savedRef = useRef<SavedShare | null>(null);

  useEffect(() => {
    setShareResult(null);
  }, [username, blockedReason, logos, blankIconIds, preset.id, size.id, sort, chipShape, maxLogos, transparentChips]);

  const share = useCallback(
    async (action: ShareAction) => {
      if (busyRef.current) return;
      if (blockedReason || !graphRef.current) {
        toast.info(blockedReason || "Generate your cloud first.");
        return;
      }

      busyRef.current = true;
      setBusyAction(action);
      const displayName = username.trim() || "user";
      const title = `@${displayName}'s Tech Stack`;
      const baseName = `libcloud-${displayName}-${preset.id}-${size.id}`;

      try {
        if (action === "svg" || action === "png") {
          const svg = buildSvgString(graphRef.current, preset, size);
          const blob = action === "svg"
            ? new Blob([svg], { type: "image/svg+xml" })
            : await svgToPngBlob(svg, size.width, size.height);
          downloadBlob(blob, `${baseName}.${action}`);
          toast.success(`${action.toUpperCase()} downloaded`, { id: "share-toast" });
          return;
        }

        const scene = buildScene(graphRef.current, { logos, blankIconIds, size, seed });
        const key = JSON.stringify(scene);
        const saved = savedRef.current;
        const reusable = saved?.username === displayName && saved.layoutKey === key ? saved : null;
        const options = {
          theme: preset.id,
          size: size.id,
          sort_by: sort,
          max: maxLogos,
          shape: chipShape,
        };

        const makeText = (current: SavedShare) => {
          const page = sharePageUrl(current.base, current.shareId, preset.id);
          if (action === "link") return page;
          const image = shareImageUrl(current.base, current.shareId, { ...options, size: "readme" });
          return `[![${title}](${image})](${page})`;
        };

        let base = reusable?.base;
        const snapshot = `@${displayName} · ${preset.label} · ${action === "readme" ? "README" : size.label}`;
        const makeResult = (text: string): ShareResult => ({
          kind: action, text, snapshot, copied: false,
        });

        let result: ShareResult;
        let copied: boolean;
        if (reusable) {
          // Cached shares copy immediately, within the click's user gesture.
          result = makeResult(makeText(reusable));
          setShareResult(result);
          copied = await copyText(result.text);
        } else {
          toast.loading("Creating share…", { id: "share-toast" });
          const pendingText = (async () => {
            const compactScene = await prepareShareScene(scene);
            const response = await createShare({
              username: displayName,
              title,
              defaults: {
                theme: preset.id,
                size: size.id,
                sort_by: sort,
                max_logos: maxLogos,
                shape: chipShape,
              },
              scene: compactScene,
            });
            const current = {
              shareId: response.share_id,
              layoutKey: key,
              base: baseFromPageUrl(response.page_url),
              username: displayName,
            };
            savedRef.current = current;
            base = current.base;
            const text = makeText(current);
            // Always reveal exactly the requested output, regardless of clipboard permission.
            setShareResult(makeResult(text));
            return text;
          })();

          // Start the clipboard write before awaiting the share request.
          const copying = copyDeferredText(pendingText);
          copied = await copying;
          result = makeResult(await pendingText);
        }

        const completed = { ...result, copied };
        setShareResult(completed);
        showCopyResult(completed, base);
      } catch (error) {
        toast.error(action === "svg" || action === "png" ? "Could not download image" : "Could not create share", {
          id: "share-toast",
          description: error instanceof Error ? error.message : "Please try again.",
        });
      } finally {
        busyRef.current = false;
        setBusyAction(null);
      }
    },
    [blockedReason, graphRef, username, preset, size, sort, maxLogos, chipShape, seed, logos, blankIconIds],
  );

  const copyResult = useCallback(async () => {
    if (!shareResult || busyRef.current) return;
    const copied = await copyText(shareResult.text);
    const result = { ...shareResult, copied };
    setShareResult((current) => current?.text === result.text ? result : current);
    showCopyResult(result);
  }, [shareResult]);

  return { share, shareResult, copyResult, busyAction };
}

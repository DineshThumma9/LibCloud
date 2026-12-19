import { useCallback, useMemo, useState } from "react";
import type { RefObject } from "react";
import { toast } from "sonner";
import { createShare, shareImageUrl, sharePageUrl } from "../api";
import type { CanvasSize, ChipShape, Preset, SortId } from "../lib/presets";
import {
  buildScene,
  buildSvgString,
  svgToPngDataUrl,
  type ScenePayload,
} from "../lib/svgExport";
import type { Logo } from "../schemas";
import { prepareShareScene } from "../lib/shareScene";

export type ShareAction = "link" | "readme" | "svg" | "png";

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
  hasLogos: boolean;
};

type SavedShare = {
  shareId: string;
  /** JSON of the layout-only scene. Display options stay out of the ID. */
  layoutKey: string;
  base: string;
  username: string;
  logoSignature: string;
};

function downloadUrl(url: string, filename: string) {
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
}

async function copyText(text: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    try {
      const textarea = document.createElement("textarea");
      textarea.value = text;
      textarea.setAttribute("readonly", "");
      textarea.style.position = "fixed";
      textarea.style.opacity = "0";
      document.body.appendChild(textarea);
      textarea.select();
      const ok = document.execCommand("copy");
      document.body.removeChild(textarea);
      return ok;
    } catch {
      return false;
    }
  }
}

function logoSignature(logos: Logo[]): string {
  return logos.map((logo) => `${logo.slug}:${logo.count}`).join("|");
}

function layoutKey(scene: ScenePayload): string {
  return JSON.stringify(scene);
}

/** Derive the deployment base URL from the server-generated page URL. */
function baseFromPageUrl(pageUrl: string): string {
  const index = pageUrl.lastIndexOf("/s/");
  if (index >= 0) return pageUrl.slice(0, index);
  return typeof window !== "undefined" ? window.location.origin : "";
}

function buildMarkdown(
  title: string,
  base: string,
  shareId: string,
  options: { theme: string; size: string; sort_by: string; max: number; shape: string }
): string {
  const image = shareImageUrl(base, shareId, options);
  const page = sharePageUrl(base, shareId, options.theme);
  return `[![${title}](${image})](${page})`;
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
  hasLogos,
}: UseShareArgs) {
  const [saved, setSaved] = useState<SavedShare | null>(null);

  const signature = useMemo(() => logoSignature(logos), [logos]);

  const share = useCallback(
    async (action: ShareAction) => {
      if (!hasLogos || !graphRef.current) {
        toast.error("No logos to export yet", {
          description: "Generate your cloud first.",
        });
        return;
      }

      const displayName = username.trim() || "user";
      const title = `@${displayName}'s Tech Stack`;
      const baseName = `libcloud-${username.trim() || "stack"}-${preset.id}-${size.id}`;

      if (action === "svg") {
        const svg = buildSvgString(graphRef.current, preset, size);
        const blob = new Blob([svg], { type: "image/svg+xml" });
        const url = URL.createObjectURL(blob);
        downloadUrl(url, `${baseName}.svg`);
        URL.revokeObjectURL(url);
        toast.success("SVG downloaded");
        return;
      }

      if (action === "png") {
        try {
          const svg = buildSvgString(graphRef.current, preset, size);
          const png = await svgToPngDataUrl(svg, size.width, size.height);
          downloadUrl(png, `${baseName}.png`);
          toast.success("PNG downloaded");
        } catch (e: any) {
          toast.error("Could not create PNG", {
            description: e?.message || "Rasterizing the cloud failed",
          });
        }
        return;
      }

      try {
        const scene = buildScene(graphRef.current, {
          logos,
          blankIconIds,
          size,
          seed,
        });
        const key = layoutKey(scene);

        const reusable =
          saved &&
          saved.username === username &&
          saved.logoSignature === signature &&
          saved.layoutKey === key
            ? saved
            : null;

        let current = reusable;
        if (!current) {
          toast.loading("Creating share link...", { id: "share-toast" });
          const compactScene = await prepareShareScene(scene);
          const res = await createShare({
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
          current = {
            shareId: res.share_id,
            layoutKey: key,
            base: baseFromPageUrl(res.page_url),
            username,
            logoSignature: signature,
          };
          setSaved(current);
        }

        const options = {
          theme: preset.id,
          size: size.id,
          sort_by: sort,
          max: maxLogos,
          shape: chipShape,
        };
        // README embeds are always the README card, regardless of the
        // currently selected canvas size.
        const markdown = buildMarkdown(title, current.base, current.shareId, {
          ...options,
          size: "readme",
        });
        const pageUrl = sharePageUrl(current.base, current.shareId, preset.id);

        const copied = await copyText(action === "readme" ? markdown : pageUrl);

        if (!copied) {
          toast.info("Share created", {
            id: "share-toast",
            description:
              action === "readme"
                ? "Browser blocked auto-copy — copy the README Markdown from the panel."
                : `Share ready: ${pageUrl}`,
            duration: 5000,
          });
        } else if (action === "readme") {
          if (!current.base.startsWith("https://")) {
            toast.warning("README Markdown copied", {
              id: "share-toast",
              description:
                "Note: Localhost URLs won't display on public GitHub READMEs until deployed with a public HTTPS domain.",
              duration: 5000,
            });
          } else {
            toast.success("README Markdown copied", {
              id: "share-toast",
              description: "Paste it directly into your GitHub README.",
            });
          }
        } else {
          toast.success("Link copied", {
            id: "share-toast",
            description: pageUrl,
          });
        }
      } catch (e: any) {
        toast.error("Failed to create share", {
          id: "share-toast",
          description: e?.message || "Could not save share",
        });
      }
    },
    [
      graphRef,
      hasLogos,
      username,
      preset,
      size,
      sort,
      maxLogos,
      chipShape,
      seed,
      logos,
      blankIconIds,
      signature,
      saved,
    ]
  );

  const shareMarkdown = useMemo(() => {
    if (!saved || saved.username !== username || saved.logoSignature !== signature) {
      return null;
    }
    return buildMarkdown(`@${username.trim() || "user"}'s Tech Stack`, saved.base, saved.shareId, {
      theme: preset.id,
      size: "readme",
      sort_by: sort,
      max: maxLogos,
      shape: chipShape,
    });
  }, [saved, username, signature, preset.id, size.id, sort, maxLogos, chipShape]);

  return { share, shareMarkdown };
}

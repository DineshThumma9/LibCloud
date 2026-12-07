import { useCallback, useState } from "react";
import type { RefObject } from "react";
import { toast } from "sonner";
import { createShare } from "../api";
import type { CanvasSize, Preset } from "../lib/presets";
import { buildSvgString, svgToPngDataUrl } from "../lib/svgExport";

export type ShareAction = "link" | "readme" | "svg" | "png";

type UseShareArgs = {
  graphRef: RefObject<SVGSVGElement | null>;
  username: string;
  preset: Preset;
  size: CanvasSize;
  hasLogos: boolean;
};

type LastShare = {
  markdown: string;
  username: string;
  presetId: string;
  sizeId: string;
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

export function useShare({
  graphRef,
  username,
  preset,
  size,
  hasLogos,
}: UseShareArgs) {
  const [lastShare, setLastShare] = useState<LastShare | null>(null);

  const share = useCallback(
    async (action: ShareAction) => {
      if (!hasLogos || !graphRef.current) {
        toast.error("No logos to export yet", {
          description: "Generate your cloud first.",
        });
        return;
      }

      const svg = buildSvgString(graphRef.current, preset, size);
      const displayName = username.trim() || "user";
      const baseName = `libcloud-${username.trim() || "stack"}-${preset.id}-${size.id}`;

      if (action === "svg") {
        const blob = new Blob([svg], { type: "image/svg+xml" });
        const url = URL.createObjectURL(blob);
        downloadUrl(url, `${baseName}.svg`);
        URL.revokeObjectURL(url);
        toast.success("SVG downloaded");
        return;
      }

      if (action === "png") {
        try {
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
        toast.loading("Creating share link...", { id: "share-toast" });
        let pngBase64 = "";
        try {
          pngBase64 = await svgToPngDataUrl(svg, size.width, size.height);
        } catch (e) {
          console.warn("Could not rasterize cloud image for social preview:", e);
        }

        const res = await createShare({
          username: displayName,
          svg_data: svg,
          png_base64: pngBase64,
          title: `@${displayName}'s Tech Stack`,
        });

        setLastShare({
          markdown: res.markdown,
          username,
          presetId: preset.id,
          sizeId: size.id,
        });

        const copied = await copyText(
          action === "readme" ? res.markdown : res.page_url
        );

        if (!copied) {
          toast.info("Share created", {
            id: "share-toast",
            description:
              action === "readme"
                ? "Browser blocked auto-copy — copy the README Markdown from the panel."
                : `Share ready: ${res.page_url}`,
            duration: 5000,
          });
        } else if (action === "readme") {
          const isLocal = !res.svg_url?.startsWith("https://");

          if (isLocal) {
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
            description: res.page_url,
          });
        }
      } catch (e: any) {
        toast.error("Failed to create share", {
          id: "share-toast",
          description: e.message || "Could not save share",
        });
      }
    },
    [graphRef, hasLogos, preset, size, username]
  );

  const shareMarkdown =
    lastShare &&
    lastShare.username === username &&
    lastShare.presetId === preset.id &&
    lastShare.sizeId === size.id &&
    hasLogos
      ? lastShare.markdown
      : null;

  return { share, shareMarkdown };
}

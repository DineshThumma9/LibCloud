import type { Logo } from "../schemas";
import { normalizeIcon } from "./color";
import { presetCssVars, type CanvasSize, type Preset } from "./presets";

export type SceneChip = "auto" | "dark" | "transparent";

export interface SceneNodePayload {
  slug: string;
  name: string;
  count: number;
  /** Normalised against canvas width. */
  x: number;
  /** Normalised against canvas height. */
  y: number;
  /** Normalised against min(canvas width, canvas height). */
  r: number;
  chip: SceneChip;
  letter: string;
  /** Shared icon when light and dark variants are identical. */
  icon: string;
  icon_light: string;
  icon_dark: string;
}

export interface ScenePayload {
  canvas: { width: number; height: number };
  seed: string;
  nodes: SceneNodePayload[];
}

export async function svgToPngBlob(
  svg: string,
  width = 1600,
  height = 900
): Promise<Blob> {
  const blob = new Blob([svg], { type: "image/svg+xml;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  try {
    const image = document.createElement("img");
    await new Promise<void>((resolve, reject) => {
      image.onload = () => resolve();
      image.onerror = () => reject(new Error("Could not rasterize SVG"));
      image.src = url;
    });
    const canvas = document.createElement("canvas");
    canvas.width = width;
    canvas.height = height;
    const ctx = canvas.getContext("2d");
    if (!ctx) throw new Error("Canvas is not supported");
    ctx.drawImage(image, 0, 0, canvas.width, canvas.height);
    return await new Promise<Blob>((resolve, reject) => {
      canvas.toBlob((png) => {
        if (png) resolve(png);
        else reject(new Error("Could not encode PNG"));
      }, "image/png");
    });
  } finally {
    URL.revokeObjectURL(url);
  }
}

/** Clone the rendered cloud and flatten it into a standalone SVG string. */
export function buildSvgString(
  source: SVGSVGElement,
  preset: Preset,
  size: CanvasSize
): string {
  const clone = source.cloneNode(true) as SVGSVGElement;
  clone.querySelector(".cloud-tip-layer")?.remove();
  // Entrance and hover effects are transient UI state, not part of an exported image.
  for (const motion of clone.querySelectorAll<SVGGElement>(".logo-motion")) {
    motion.removeAttribute("transform");
    motion.style.removeProperty("transform");
    motion.style.removeProperty("opacity");
  }
  clone.setAttribute("width", String(size.width));
  clone.setAttribute("height", String(size.height));
  clone.setAttribute("viewBox", `0 0 ${size.width} ${size.height}`);
  for (const [name, value] of Object.entries(presetCssVars(preset))) {
    clone.style.setProperty(name, value);
  }
  return new XMLSerializer().serializeToString(clone);
}

const round4 = (value: number) => Math.round(value * 10000) / 10000;

function iconVariants(logo: Logo | undefined, blank: boolean) {
  if (!logo || blank) {
    return { icon: "", icon_light: "", icon_dark: "" };
  }
  const light = normalizeIcon(logo.icon_light || logo.icon) ?? logo.icon_light ?? logo.icon ?? "";
  const dark = normalizeIcon(logo.icon_dark || logo.icon) ?? logo.icon_dark ?? logo.icon ?? "";
  if (light && light === dark) {
    return { icon: light, icon_light: "", icon_dark: "" };
  }
  return { icon: "", icon_light: light, icon_dark: dark };
}

/**
 * Serialise the settled SVG canvas into a theme-agnostic layout snapshot.
 *
 * Positions come from the D3 transforms and the chip kind from the semantic
 * data attributes on each node, so the backend can re-render the exact same
 * cloud under any theme, size or sort order.
 */
export function buildScene(
  source: SVGSVGElement,
  options: {
    logos: Logo[];
    blankIconIds: Set<string>;
    size: CanvasSize;
    seed: string;
  }
): ScenePayload {
  const { logos, blankIconIds, size, seed } = options;
  const bySlug = new Map(logos.map((logo) => [logo.slug, logo]));
  const minDimension = Math.min(size.width, size.height);

  const nodes: SceneNodePayload[] = [];
  for (const group of source.querySelectorAll<SVGGElement>("g.logo-node")) {
    const match = /translate\(\s*([-+\d.eE]+)[,\s]+([-+\d.eE]+)\s*\)/.exec(
      group.getAttribute("transform") || ""
    );
    const x = match ? Number(match[1]) : NaN;
    const y = match ? Number(match[2]) : NaN;
    const radius = Number(
      group.dataset.radius ||
        group.querySelector("circle")?.getAttribute("r") ||
        0
    );

    if (!Number.isFinite(x) || !Number.isFinite(y) || !Number.isFinite(radius) || radius <= 0) {
      throw new Error("The cloud layout is still settling. Please try again.");
    }

    const slug = group.dataset.slug || "";
    const logo = bySlug.get(slug);
    const blank = blankIconIds.has(logo?.id ?? "") || !logo?.icon;
    const name = group.dataset.name || slug;
    const chip = (group.dataset.chip as SceneChip | undefined) || "auto";

    nodes.push({
      slug,
      name,
      count: Number(group.dataset.count || 0),
      x: round4(Math.max(0, Math.min(1, x / size.width))),
      y: round4(Math.max(0, Math.min(1, y / size.height))),
      r: round4(radius / minDimension),
      chip,
      letter: group.dataset.letter || name[0]?.toUpperCase() || "?",
      ...iconVariants(logo, blank),
    });
  }

  return {
    canvas: { width: size.width, height: size.height },
    seed,
    nodes,
  };
}

import type { ScenePayload } from "./svgExport";

// Match the API's per-icon validation limit and leave room for JSON metadata
// and deployment proxies when uploading large scenes.
const MAX_ICON_CHARS = 300_000;
const SHARE_ICON_BUDGET = 3_500_000;
const ICON_FIELDS = ["icon", "icon_light", "icon_dark"] as const;

type RasterizeIcon = (source: string, maxChars: number) => Promise<string>;

function iconSizeLimit(lengths: number[]): number {
  let low = 0;
  let high = MAX_ICON_CHARS;
  // Keep small vectors intact and cap only the larger assets. Counting every
  // occurrence matters because each node is serialized separately.
  while (low < high) {
    const mid = Math.ceil((low + high) / 2);
    const total = lengths.reduce((sum, length) => sum + Math.min(length, mid), 0);
    if (total <= SHARE_ICON_BUDGET) low = mid;
    else high = mid - 1;
  }
  return low;
}

/** Rasterize only icons that are too large for a share, preserving transparency. */
async function rasterizeIcon(source: string, maxChars: number): Promise<string> {
  const image = new Image();
  await new Promise<void>((resolve, reject) => {
    image.onload = () => resolve();
    image.onerror = () => reject(new Error("Could not decode a logo for sharing."));
    image.src = source;
  });
  const width = image.naturalWidth;
  const height = image.naturalHeight;
  if (!width || !height) throw new Error("Could not determine logo dimensions.");

  const canvas = document.createElement("canvas");
  const context = canvas.getContext("2d");
  if (!context) throw new Error("Could not prepare logo for sharing.");

  const vector = source.startsWith("data:image/svg+xml");
  for (const dimension of [512, 384, 256, 192, 128, 96, 64, 48, 32, 24, 16]) {
    const ratio = dimension / Math.max(width, height);
    const scale = vector ? ratio : Math.min(1, ratio);
    canvas.width = Math.max(1, Math.round(width * scale));
    canvas.height = Math.max(1, Math.round(height * scale));
    context.drawImage(image, 0, 0, canvas.width, canvas.height);
    const uri = canvas.toDataURL("image/png");
    if (uri.startsWith("data:image/png;base64,") && uri.length <= maxChars) {
      return uri;
    }
  }
  throw new Error("Could not reduce a logo enough to share this cloud.");
}

/** Prepare a transport-friendly snapshot; leave the on-screen/exported cloud intact. */
export async function prepareShareScene(
  scene: ScenePayload,
  rasterize: RasterizeIcon = rasterizeIcon
): Promise<ScenePayload> {
  const sources = scene.nodes.flatMap((node) =>
    ICON_FIELDS.map((field) => node[field]).filter(Boolean)
  );
  const limit = iconSizeLimit(sources.map((source) => source.length));
  const large = [...new Set(sources.filter((source) => source.length > limit))];
  if (large.length === 0) return scene;

  const replacements = new Map<string, string>();
  // Bound simultaneous image decodes/canvases, especially for 500-logo scenes.
  for (let offset = 0; offset < large.length; offset += 4) {
    await Promise.all(large.slice(offset, offset + 4).map(async (source) => {
      const compact = await rasterize(source, limit);
      if (!compact.startsWith("data:image/") || compact.length > limit) {
        throw new Error("Could not fit a logo within the share size limit.");
      }
      replacements.set(source, compact);
    }));
  }

  return {
    ...scene,
    nodes: scene.nodes.map((node) => ({
      ...node,
      icon: replacements.get(node.icon) ?? node.icon,
      icon_light: replacements.get(node.icon_light) ?? node.icon_light,
      icon_dark: replacements.get(node.icon_dark) ?? node.icon_dark,
    })),
  };
}

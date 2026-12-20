import { readSSEStream, type StreamOptions } from "./streaming";
import type { ScenePayload } from "./lib/svgExport";

type LibCloudParams = {
  username: string;
  token?: string;
  scanAll?: boolean;
};

/**
 * Starts the SSE scan. Display controls are client-side, so only the scan
 * identity goes to the backend. The token travels in the Authorization header,
 * never in the URL.
 */
export async function startLibCloudStream(
  params: LibCloudParams,
  options: StreamOptions = {}
): Promise<void> {
  const query = new URLSearchParams({ username: params.username.trim() });
  if (params.scanAll) query.set("scan_all", "true");
  const endpoint = `/libcloud?${query.toString()}`;

  const response = await fetch(endpoint, {
    method: "GET",
    credentials: "include",
    headers: {
      Accept: "text/event-stream",
      ...(params.token ? { Authorization: `Bearer ${params.token}` } : {}),
    },
    signal: options.signal,
  });

  if (!response.ok) {
    let errorDetail = `HTTP ${response.status}`;
    try {
      const data = await response.json();
      if (typeof data?.detail === "string") {
        errorDetail = data.detail;
      } else if (Array.isArray(data?.detail)) {
        errorDetail = data.detail.map((m: any) => m.msg || m.message).join(", ");
      } else if (data?.message) {
        errorDetail = data.message;
      }
    } catch {
      try {
        const text = await response.text();
        if (text) errorDetail = text;
      } catch {
        // ignore
      }
    }
    throw new Error(errorDetail);
  }

  await readSSEStream(response, options);
}

interface ShareWindowParams {
  theme?: string;
  size?: string;
  sort_by?: string;
  max?: number;
  shape?: string;
}

export interface SceneDefaults {
  theme: string;
  size: string;
  sort_by: string;
  max_logos: number;
  shape: string;
}

export interface ShareResponse {
  share_id: string;
  page_url: string;
  svg_url: string;
  png_url: string;
  og_url: string;
  markdown: string;
  variants: Record<string, string>;
}

export interface OAuthStatus {
  enabled: boolean;
  connected: boolean;
}

export async function getOAuthStatus(): Promise<OAuthStatus> {
  try {
    const response = await fetch("/api/auth/status", {
      credentials: "include",
      cache: "no-store",
    });
    if (!response.ok) return { enabled: false, connected: false };
    const data = (await response.json()) as Partial<OAuthStatus>;
    return {
      enabled: Boolean(data.enabled),
      connected: Boolean(data.connected),
    };
  } catch {
    return { enabled: false, connected: false };
  }
}

export async function disconnectOAuth(): Promise<void> {
  const response = await fetch("/api/auth/disconnect", {
    method: "POST",
    credentials: "include",
  });
  if (!response.ok) throw new Error("Could not disconnect GitHub.");
}

export async function createShare(payload: {
  username: string;
  title?: string;
  defaults: SceneDefaults;
  scene: ScenePayload;
}): Promise<ShareResponse> {
  const controller = new AbortController();
  const timeout = window.setTimeout(() => controller.abort(), 30_000);
  try {
    const response = await fetch("/api/shares", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
      signal: controller.signal,
    });

    if (!response.ok) {
      let detail = response.statusText || `HTTP ${response.status}`;
      try {
        const data = await response.json();
        if (typeof data?.detail === "string") {
          detail = data.detail;
        } else if (Array.isArray(data?.detail)) {
          detail = data.detail.map((item: any) => item.msg || item.message).join(", ");
        } else if (data?.message) {
          detail = data.message;
        }
      } catch {
        // Keep the status text.
      }
      throw new Error(detail || "Could not save share");
    }

    const data = await response.json() as ShareResponse;
    if (!data.share_id || typeof data.page_url !== "string" || !data.page_url) {
      throw new Error("The share service returned an incomplete link. Please try again.");
    }
    return data;
  } catch (error) {
    if (controller.signal.aborted) throw new Error("Share creation timed out. Please try again.");
    throw error;
  } finally {
    window.clearTimeout(timeout);
  }
}

/** Build a themed image URL for an existing immutable share. */
export function shareImageUrl(
  base: string,
  shareId: string,
  params: ShareWindowParams
): string {
  const query = new URLSearchParams();
  if (params.theme) query.set("theme", params.theme);
  if (params.size) query.set("size", params.size);
  if (params.sort_by) query.set("sort_by", params.sort_by);
  if (params.max) query.set("max", String(params.max));
  if (params.shape) query.set("shape", params.shape);
  return `${base}/s/${shareId}/cloud.svg?${query.toString()}`;
}

/** Build the public page URL for an existing immutable share. */
export function sharePageUrl(
  base: string,
  shareId: string,
  theme?: string
): string {
  return theme
    ? `${base}/s/${shareId}?theme=${encodeURIComponent(theme)}`
    : `${base}/s/${shareId}`;
}


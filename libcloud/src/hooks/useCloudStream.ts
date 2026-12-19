import { useCallback, useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { startLibCloudStream } from "../api";
import { ScanError } from "../streaming";
import { useCloudStore } from "../state";

type UseCloudStreamArgs = {
  username: string;
  token: string;
  scanAll: boolean;
};

export function useCloudStream({ username, token, scanAll }: UseCloudStreamArgs) {
  const [isLoading, setIsLoading] = useState(false);
  const [statusText, setStatusText] = useState("");
  const [rateLimited, setRateLimited] = useState(false);
  const abortControllerRef = useRef<AbortController | null>(null);
  const resetStore = useCloudStore((s) => s.reset);

  const abortStream = useCallback(() => {
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
      abortControllerRef.current = null;
    }
    setIsLoading(false);
  }, []);

  const streamResponse = useCallback(async (tokenOverride?: string) => {
    abortStream();
    resetStore();
    setRateLimited(false);

    const controller = new AbortController();
    abortControllerRef.current = controller;
    setIsLoading(true);
    setStatusText("Connecting to server...");

    try {
      await startLibCloudStream(
        {
          username: username.trim(),
          token: (tokenOverride ?? token).trim() || undefined,
          scanAll,
        },
        {
          signal: controller.signal,
          onStatusChange: (text) => {
            if (abortControllerRef.current === controller) {
              setStatusText(text);
            }
          },
          onEvent: (type, data) => {
            if (abortControllerRef.current !== controller) return;
            useCloudStore.getState().handleEvent(type, data);
            if (type === "warn" && data.code === "github_rate_limit") setRateLimited(true);
            if (type === "warn" && data.code === "github_dependency_scope") {
              toast.warning("GitHub dependency graph unavailable", {
                description: "Reconnect GitHub or use a PAT with public_repo for faster scans. This scan will continue with repository files.",
              });
            }
          },
          onError: (err) => {
            if (abortControllerRef.current !== controller) return;
            setIsLoading(false);
            if (err instanceof ScanError && err.code === "github_rate_limit") {
              setRateLimited(true);
              setStatusText("GitHub rate limit reached");
              return;
            }
            toast.error("Stream Error", {
              description: err.message || "Pipeline error occurred",
            });
          },
          onDone: () => {
            if (abortControllerRef.current !== controller) return;
            setIsLoading(false);
          },
        }
      );
    } catch (e: any) {
      if (abortControllerRef.current !== controller) return;
      if (e?.name === "AbortError") {
        setStatusText("Stream cancelled");
      } else {
        console.error("Stream error:", e);
        setStatusText(`Connection failed: ${e?.message || e}`);
        toast.error("Stream connection failed", {
          description: e?.message || "Could not reach backend",
        });
      }
    } finally {
      if (abortControllerRef.current === controller) {
        abortControllerRef.current = null;
        setIsLoading(false);
      }
    }
  }, [abortStream, resetStore, token, username, scanAll]);

  const handleGenerate = useCallback((tokenOverride?: string) => {
    if (!username.trim()) {
      toast.error("Please enter a valid GitHub username");
      return;
    }
    streamResponse(tokenOverride);
  }, [streamResponse, username]);

  useEffect(() => {
    return () => {
      abortStream();
    };
  }, [abortStream]);

  return { isLoading, statusText, rateLimited, handleGenerate, abortStream };
}

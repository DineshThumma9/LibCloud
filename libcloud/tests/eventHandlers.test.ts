import { describe, it } from "node:test";
import assert from "node:assert";
import type { Logo } from "../src/schemas";
import { eventMessages } from "../src/schemas";
import {
  EVENT_HANDLERS,
  type ScanProgress,
} from "../src/state/eventHandlers";

function makeProgress(): ScanProgress {
  return {
    phase: "idle",
    username: "user",
    totalRepos: 1,
    scannedRepos: 1,
    currentRepo: "",
    totalIcons: 0,
    resolvedIcons: 0,
    failedIcons: 0,
    percent: 0,
  };
}

describe("EVENT_HANDLERS", () => {
  it("preserves accumulated count when packages share a SLUG_MAP slug and resolve to different icons", () => {
    const nextLogos = new Map<string, Logo>();
    const nextProgress = makeProgress();

    EVENT_HANDLERS["package.found"](
      {
        repo: "repo-a",
        packages: [
          { slug: "python", name: "Black", count: 2, dep_origin: "py" },
          { slug: "python", name: "Beautiful Soup", count: 3, dep_origin: "py" },
        ],
      },
      { nextLogos, nextProgress }
    );

    EVENT_HANDLERS["icon.resolved"](
      {
        slug: "python",
        name: "Black",
        icon: "data:image/png;base64,BLACK",
        count: 2,
      },
      { nextLogos, nextProgress }
    );

    EVENT_HANDLERS["icon.resolved"](
      {
        slug: "python",
        name: "Beautiful Soup",
        icon: "data:image/png;base64,BS4",
        count: 3,
      },
      { nextLogos, nextProgress }
    );

    const logo = nextLogos.get("python");
    assert.ok(logo);
    assert.strictEqual(logo.status, "resolved");
    assert.strictEqual(logo.count, 5);
  });

  it("removes pre-merged family placeholders via icon.merged and keeps combined count", () => {
    const nextLogos = new Map<string, Logo>();
    const nextProgress = makeProgress();

    EVENT_HANDLERS["package.found"](
      {
        repo: "repo-a",
        packages: [
          { slug: "@remotion/bundler", name: "@remotion/bundler", count: 2, dep_origin: "ts" },
          { slug: "@remotion/player", name: "@remotion/player", count: 3, dep_origin: "ts" },
        ],
      },
      { nextLogos, nextProgress }
    );

    EVENT_HANDLERS["icon.merged"](
      {
        winner_slug: "@remotion/player",
        winner_name: "@remotion/player",
        absorbed: [{ slug: "@remotion/bundler", name: "@remotion/bundler", count: 2 }],
        total_count: 5,
      },
      { nextLogos, nextProgress }
    );

    EVENT_HANDLERS["icon.resolved"](
      {
        slug: "@remotion/player",
        name: "@remotion/player",
        icon: "data:image/png;base64,REMOTION",
        count: 5,
      },
      { nextLogos, nextProgress }
    );

    assert.strictEqual(nextLogos.has("@remotion/bundler"), false);
    const winner = nextLogos.get("@remotion/player");
    assert.ok(winner);
    assert.strictEqual(winner.status, "resolved");
    assert.strictEqual(winner.count, 5);
  });

  it("folds same-slug absorbed entries into winner without deleting winner", () => {
    const nextLogos = new Map<string, Logo>();
    const nextProgress = makeProgress();

    EVENT_HANDLERS["package.found"](
      {
        repo: "repo-a",
        packages: [{ slug: "bun", name: "Bun", count: 2, dep_origin: "ts" }],
      },
      { nextLogos, nextProgress }
    );

    EVENT_HANDLERS["icon.merged"](
      {
        winner_slug: "bun",
        winner_name: "Bun",
        absorbed: [{ slug: "bun", name: "bun", count: 3 }],
        total_count: 5,
      },
      { nextLogos, nextProgress }
    );

    const winner = nextLogos.get("bun");
    assert.ok(winner);
    assert.strictEqual(winner.count, 5);
  });

  it("formats shadow-mode done summary with would-apply and would-merge counts", () => {
    const msg = eventMessages.done({
      ml: {
        mode: "shadow",
        artifact_loaded: true,
        alias_would_apply: 2,
        generic_would_reject: 1,
        family_would_merge: 3,
        phash_would_merge: 4,
      },
    });
    assert.strictEqual(
      msg,
      "Scan complete · ML would apply 2 family aliases · would reject 1 placeholder icon · would merge 7 duplicate logos"
    );
  });
});

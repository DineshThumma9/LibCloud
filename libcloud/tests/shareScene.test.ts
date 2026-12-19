import { describe, it } from "node:test";
import assert from "node:assert/strict";
import { prepareShareScene } from "../src/lib/shareScene";
import type { ScenePayload } from "../src/lib/svgExport";

const small = "data:image/svg+xml;base64,PHN2Zy8+";
const largeIcon = (size: number) => "data:image/png;base64," + "A".repeat(size);

function scene(icons: string[]): ScenePayload {
  return {
    canvas: { width: 1400, height: 900 },
    seed: "octocat",
    nodes: icons.map((icon, i) => ({
      slug: `logo-${i}`,
      name: `Logo ${i}`,
      count: 1,
      x: 0.5,
      y: 0.5,
      r: 0.03,
      chip: "auto",
      letter: "L",
      icon,
      icon_light: "",
      icon_dark: "",
    })),
  };
}

describe("share scene preparation", () => {
  it("preserves small SVG logos and normal-sized scenes exactly", async () => {
    const original = scene([small, small]);
    assert.equal(await prepareShareScene(original, async () => {
      throw new Error("Unexpected rasterization");
    }), original);
  });

  it("compacts oversized variants and leaves the original scene intact", async () => {
    const oversized = largeIcon(350_000);
    const original = scene([small, oversized, oversized]);
    original.nodes[1].icon = "";
    original.nodes[1].icon_light = oversized;
    original.nodes[1].icon_dark = small;
    let calls = 0;
    const result = await prepareShareScene(original, async (source, maxChars) => {
      calls++;
      assert.equal(source, oversized);
      assert.equal(maxChars, 300_000);
      return small;
    });

    assert.equal(calls, 1);
    assert.equal(original.nodes[1].icon_light, oversized);
    assert.equal(result.nodes[0].icon, small);
    assert.equal(result.nodes[1].icon_light, small);
    assert.equal(result.nodes[1].icon_dark, small);
    assert.equal(result.nodes[2].icon, small);
    assert.deepEqual(result.nodes[2].x, original.nodes[2].x);
  });

  it("compacts only larger icons when the total payload is too big", async () => {
    const medium = largeIcon(200_000);
    const original = scene([small, ...Array.from({ length: 30 }, () => medium)]);
    const result = await prepareShareScene(original, async (source, maxChars) => {
      assert.equal(source, medium);
      assert.ok(maxChars < 200_000);
      return largeIcon(maxChars - 30);
    });
    assert.equal(result.nodes[0].icon, small);
    assert.ok(result.nodes.reduce((total, node) => total + node.icon.length, 0) <= 3_500_000);
  });
});

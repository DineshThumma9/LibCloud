import { describe, it } from "node:test";
import assert from "node:assert";
import { buildEdges } from "../src/lib/edges";
import type { SimNode } from "../src/useForceLayout";

function makeNode(id: string, x?: number, y?: number): SimNode {
  return {
    id,
    x,
    y,
    radius: 20,
    slug: id,
    name: id,
    count: 1,
  };
}

describe("buildEdges", () => {
  it("returns empty array for fewer than 2 positioned nodes", () => {
    assert.deepStrictEqual(buildEdges([]), []);
    assert.deepStrictEqual(buildEdges([makeNode("a", 10, 20)]), []);
    assert.deepStrictEqual(buildEdges([makeNode("a"), makeNode("b")]), []);
  });

  it("connects two positioned nodes with a single edge", () => {
    const nodes = [makeNode("a", 0, 0), makeNode("b", 10, 0)];
    const edges = buildEdges(nodes);
    assert.strictEqual(edges.length, 1);
    assert.strictEqual(edges[0].key, "a|b");
  });

  it("connects each node to its 2 nearest neighbours", () => {
    // a at 0, b at 10, c at 20, d at 100
    const nodes = [
      makeNode("a", 0, 0),
      makeNode("b", 10, 0),
      makeNode("c", 20, 0),
      makeNode("d", 100, 0),
    ];
    const edges = buildEdges(nodes);
    const keys = new Set(edges.map((e) => e.key));

    // 'a' nearest are 'b' (dist 10) and 'c' (dist 20) -> a|b, a|c
    assert.strictEqual(keys.has("a|b"), true);
    assert.strictEqual(keys.has("a|c"), true);
    // 'd' nearest are 'c' (dist 80) and 'b' (dist 90) -> c|d, b|d
    assert.strictEqual(keys.has("c|d"), true);
    // 'a' should not connect to 'd' (dist 100)
    assert.strictEqual(keys.has("a|d"), false);
  });

  it("respects degree cap of 3 per node", () => {
    // Star topology: center at (0,0), 6 satellites around it
    const center = makeNode("center", 0, 0);
    const satellites = Array.from({ length: 6 }, (_, i) => {
      const angle = (i * 2 * Math.PI) / 6;
      return makeNode(`sat_${i}`, 5 * Math.cos(angle), 5 * Math.sin(angle));
    });
    const nodes = [center, ...satellites];
    const edges = buildEdges(nodes);

    const degree = new Map<string, number>();
    for (const edge of edges) {
      degree.set(edge.a, (degree.get(edge.a) ?? 0) + 1);
      degree.set(edge.b, (degree.get(edge.b) ?? 0) + 1);
    }

    for (const [, deg] of degree) {
      assert.ok(deg <= 3, `Degree ${deg} exceeds cap 3`);
    }
  });

  it("runs efficiently on 300 nodes in single pass", () => {
    const nodes = Array.from({ length: 300 }, (_, i) =>
      makeNode(`node_${i}`, (i % 20) * 15, Math.floor(i / 20) * 15)
    );
    const start = performance.now();
    const edges = buildEdges(nodes);
    const elapsed = performance.now() - start;

    assert.ok(edges.length > 0);
    // Single-pass O(N^2) for 300 nodes typically runs in < 10ms
    assert.ok(elapsed < 100, `Took ${elapsed}ms, expected < 100ms`);
  });
});

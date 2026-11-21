import type { SimNode } from "../useForceLayout";

export type Edge = { key: string; a: string; b: string };

export function edgeKey(a: string, b: string): string {
  return a < b ? `${a}|${b}` : `${b}|${a}`;
}

/** Connect each logo to its two nearest neighbours, capped at 3 links each. */
export function buildEdges(nodes: SimNode[]): Edge[] {
  const positioned = nodes.filter(
    (node) => typeof node.x === "number" && typeof node.y === "number"
  );
  if (positioned.length < 2) return [];

  const degree = new Map<string, number>();
  const seen = new Set<string>();
  const edges: Edge[] = [];

  const addEdge = (nodeId: string, other: SimNode | null) => {
    if (!other) return;
    const key = edgeKey(nodeId, other.id);
    if (seen.has(key)) return;
    if ((degree.get(nodeId) ?? 0) >= 3 || (degree.get(other.id) ?? 0) >= 3) {
      return;
    }
    seen.add(key);
    degree.set(nodeId, (degree.get(nodeId) ?? 0) + 1);
    degree.set(other.id, (degree.get(other.id) ?? 0) + 1);
    edges.push({ key, a: nodeId, b: other.id });
  };

  for (let i = 0; i < positioned.length; i++) {
    const node = positioned[i];
    const nx = node.x ?? 0;
    const ny = node.y ?? 0;

    let firstNear: SimNode | null = null;
    let secondNear: SimNode | null = null;
    let firstDist = Infinity;
    let secondDist = Infinity;

    for (let j = 0; j < positioned.length; j++) {
      if (i === j) continue;
      const other = positioned[j];
      if (other.id === node.id) continue;
      const dx = nx - (other.x ?? 0);
      const dy = ny - (other.y ?? 0);
      const distSq = dx * dx + dy * dy;

      if (distSq < firstDist) {
        secondDist = firstDist;
        secondNear = firstNear;
        firstDist = distSq;
        firstNear = other;
      } else if (distSq < secondDist) {
        secondDist = distSq;
        secondNear = other;
      }
    }

    addEdge(node.id, firstNear);
    addEdge(node.id, secondNear);
  }

  return edges;
}

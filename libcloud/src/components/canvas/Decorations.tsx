import { useMemo } from "react";

function hashSeed(value: string): number {
  let hash = 2166136261;
  for (let i = 0; i < value.length; i++) {
    hash ^= value.charCodeAt(i);
    hash = Math.imul(hash, 16777619);
  }
  return hash >>> 0;
}

function mulberry32(seed: number) {
  return () => {
    seed |= 0;
    seed = (seed + 0x6d2b79f5) | 0;
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

export function SpaceDecor({
  width,
  height,
  seed,
}: {
  width: number;
  height: number;
  seed: string;
}) {
  const stars = useMemo(() => {
    const random = mulberry32(hashSeed(seed));
    return Array.from({ length: 70 }, () => ({
      x: random() * width,
      y: random() * height,
      r: 0.6 + random() * 1.2,
      opacity: 0.15 + random() * 0.45,
    }));
  }, [width, height, seed]);

  const radius = Math.min(width, height);

  return (
    <g aria-hidden="true">
      {stars.map((star, index) => (
        <circle
          key={index}
          cx={star.x}
          cy={star.y}
          r={star.r}
          fill="var(--ink)"
          opacity={star.opacity}
        />
      ))}
      <circle
        cx={width / 2}
        cy={height / 2}
        r={radius * 0.28}
        fill="none"
        stroke="var(--line)"
        strokeWidth={1}
        opacity={0.5}
      />
      <circle
        cx={width / 2}
        cy={height / 2}
        r={radius * 0.42}
        fill="none"
        stroke="var(--line)"
        strokeWidth={1}
        opacity={0.3}
      />
    </g>
  );
}

export function TechyDecor({
  width,
  height,
}: {
  width: number;
  height: number;
}) {
  const inset = 22;
  const arm = 30;
  const brackets = [
    `M ${inset} ${inset + arm} V ${inset} H ${inset + arm}`,
    `M ${width - inset - arm} ${inset} H ${width - inset} V ${inset + arm}`,
    `M ${inset} ${height - inset - arm} V ${height - inset} H ${inset + arm}`,
    `M ${width - inset - arm} ${height - inset} H ${width - inset} V ${height - inset - arm}`,
  ];
  const lines = Array.from(
    { length: Math.max(0, Math.floor((height - 80) / 72)) },
    (_, index) => 56 + index * 72
  );
  const ticks = Array.from(
    { length: Math.max(0, Math.floor((width - 80) / 96)) },
    (_, index) => 64 + index * 96
  );

  return (
    <g aria-hidden="true">
      {lines.map((y) => (
        <line
          key={`line-${y}`}
          x1={inset}
          x2={width - inset}
          y1={y}
          y2={y}
          stroke="var(--line)"
          strokeWidth={1}
          opacity={0.22}
        />
      ))}
      {ticks.map((x) => (
        <line
          key={`tick-${x}`}
          x1={x}
          x2={x}
          y1={inset}
          y2={inset + 5}
          stroke="var(--line)"
          strokeWidth={1}
          opacity={0.7}
        />
      ))}
      {brackets.map((d) => (
        <path
          key={d}
          d={d}
          fill="none"
          stroke="var(--accent)"
          strokeWidth={1}
          opacity={0.55}
        />
      ))}
    </g>
  );
}

export function DotsDecor({
  width,
  height,
}: {
  width: number;
  height: number;
}) {
  return (
    <g aria-hidden="true">
      <defs>
        <pattern
          id="cloud-dots"
          width={28}
          height={28}
          patternUnits="userSpaceOnUse"
        >
          <circle cx={1.5} cy={1.5} r={1.1} fill="var(--line)" opacity={0.7} />
        </pattern>
      </defs>
      <rect width={width} height={height} fill="url(#cloud-dots)" />
    </g>
  );
}

type CanvasDecorationsProps = {
  type?: "dots" | "techy" | "stars" | "none" | "edges";
  width: number;
  height: number;
  seed: string;
};

export function CanvasDecorations({
  type,
  width,
  height,
  seed,
}: CanvasDecorationsProps) {
  if (type === "dots") return <DotsDecor width={width} height={height} />;
  if (type === "techy") return <TechyDecor width={width} height={height} />;
  if (type === "stars") return <SpaceDecor width={width} height={height} seed={seed} />;
  return null;
}

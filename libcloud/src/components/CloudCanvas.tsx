import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { CSSProperties, RefObject } from "react";
import { Cloud } from "lucide-react";
import { PLATE_ON_DARK, PLATE_ON_LIGHT } from "../lib/color";
import {
  presetCssVars,
  type CanvasSize,
  type ChipShape,
  type Preset,
  type SortId,
} from "../lib/presets";
import type { Logo } from "../schemas";
import { useCloudStore } from "../state";
import { getLogoRadius, useForceLayout } from "../useForceLayout";
import { useLogoMotion } from "../useLogoMotion";
import { buildEdges, type Edge } from "../lib/edges";
import { CloudTooltip } from "./CloudTooltip";
import { LogoNode } from "./LogoNode";
import { StatusBadge } from "./StatusBadge";
import { CanvasDecorations } from "./canvas/Decorations";

type CloudCanvasProps = {
  logos: Logo[];
  renderedIcons: Map<string, string>;
  blankIconIds: Set<string>;
  chipFills: Map<string, string>;
  preset: Preset;
  size: CanvasSize;
  sort: SortId;
  transparentChips: boolean;
  chipShape: ChipShape;
  isLoading: boolean;
  statusText: string;
  seed: string;
  graphRef: RefObject<SVGSVGElement | null>;
};

export function CloudCanvas({
  logos,
  renderedIcons,
  blankIconIds,
  chipFills,
  preset,
  size,
  sort,
  transparentChips,
  chipShape,
  isLoading,
  statusText,
  seed,
  graphRef,
}: CloudCanvasProps) {
  const { width, height } = size;
  const progress = useCloudStore((s) => s.progress);
  const tooltipRef = useRef<SVGGElement | null>(null);
  const tooltipRectRef = useRef<SVGRectElement | null>(null);
  const tooltipTextRef = useRef<SVGTextElement | null>(null);
  const tickHandlerRef = useRef<() => void>(() => {});
  const edgeElsRef = useRef<Map<string, SVGPathElement>>(new Map());
  const [edges, setEdges] = useState<Edge[]>([]);

  const { setNodeRef, simNodesRef } = useForceLayout(logos, {
    width,
    height,
    layout: preset.layout,
    sort,
    onTick: () => tickHandlerRef.current(),
  });
  const { setMotionRef, handlePointerEnter, handlePointerLeave } =
    useLogoMotion(logos);

  const counts = useMemo(() => logos.map((l) => l.count), [logos]);
  const minC = counts.length ? Math.min(...counts) : 1;
  const maxC = counts.length ? Math.max(...counts) : 1;

  const getRadius = (count: number) =>
    getLogoRadius(count, minC, maxC, logos.length, sort);

  const updateEdges = useCallback(() => {
    if (edges.length === 0) return;
    const nodes = simNodesRef.current;
    for (const edge of edges) {
      const a = nodes.get(edge.a);
      const b = nodes.get(edge.b);
      const el = edgeElsRef.current.get(edge.key);
      if (
        !el ||
        !a ||
        !b ||
        typeof a.x !== "number" ||
        typeof a.y !== "number" ||
        typeof b.x !== "number" ||
        typeof b.y !== "number"
      ) {
        continue;
      }
      const midX = (a.x + b.x) / 2;
      const midY = (a.y + b.y) / 2;
      const dx = b.x - a.x;
      const dy = b.y - a.y;
      el.setAttribute(
        "d",
        `M ${a.x} ${a.y} Q ${midX - dy * 0.12} ${midY + dx * 0.12} ${b.x} ${b.y}`
      );
    }
  }, [edges, simNodesRef]);

  useEffect(() => {
    tickHandlerRef.current = updateEdges;
  }, [updateEdges]);

  useEffect(() => {
    updateEdges();
  }, [updateEdges]);

  useEffect(() => {
    if (preset.decorations !== "edges" || logos.length < 2) {
      return;
    }
    const timer = window.setTimeout(() => {
      setEdges(buildEdges(Array.from(simNodesRef.current.values())));
    }, 400);
    return () => window.clearTimeout(timer);
  }, [logos, preset.decorations, simNodesRef]);

  const showTooltip = (
    node: SVGGElement,
    name: string,
    count: number,
    radius: number
  ) => {
    const tip = tooltipRef.current;
    const rect = tooltipRectRef.current;
    const text = tooltipTextRef.current;
    if (!tip || !rect || !text) return;

    const match = /translate\(([-\d.]+),\s*([-\d.]+)\)/.exec(
      node.getAttribute("transform") || ""
    );
    const x = match ? Number(match[1]) : 0;
    const y = match ? Number(match[2]) : 0;

    text.textContent = `${name} (×${count})`;
    const tooltipWidth = Math.max(Math.ceil(text.getComputedTextLength()) + 22, 68);
    const tooltipHeight = 27;
    const gap = 10;

    const aboveTop = y - radius - gap - tooltipHeight;
    const belowTop = y + radius + gap;
    let rectY: number;
    if (aboveTop >= 4) {
      rectY = -radius - gap - tooltipHeight;
    } else if (belowTop + tooltipHeight <= height - 4) {
      rectY = radius + gap;
    } else {
      rectY = Math.max(4 - y, Math.min(height - tooltipHeight - 4 - y, aboveTop));
    }

    const clampedX = Math.max(
      tooltipWidth / 2 + 4,
      Math.min(width - tooltipWidth / 2 - 4, x)
    );

    tip.setAttribute("transform", `translate(${clampedX}, ${y})`);
    rect.setAttribute("x", String(-tooltipWidth / 2));
    rect.setAttribute("y", String(rectY));
    rect.setAttribute("width", String(tooltipWidth));
    rect.setAttribute("height", String(tooltipHeight));
    text.setAttribute("x", "0");
    text.setAttribute("y", String(rectY + tooltipHeight / 2));
    tip.dataset.visible = "true";
  };

  const hideTooltip = () => {
    if (tooltipRef.current) tooltipRef.current.dataset.visible = "false";
  };

  return (
    <div className="relative flex w-full flex-grow items-center justify-center overflow-hidden h-[calc(100vh-130px)]">
      {logos.length === 0 ? (
        isLoading && statusText ? (
          <StatusBadge text={statusText} variant="center" progress={progress} />
        ) : (
          <div className="flex select-none flex-col items-center gap-3 text-muted">
            <Cloud className="h-8 w-8 opacity-50" />
            <span className="text-sm">Enter a GitHub username to build your stack</span>
          </div>
        )
      ) : (
        <>
          <svg
            ref={graphRef}
            viewBox={`0 0 ${width} ${height}`}
            className="h-full w-full select-none"
            style={{ display: "block", ...presetCssVars(preset) } as CSSProperties}
          >
            <defs>
              <filter
                id="logo-shadow"
                x="-30%"
                y="-30%"
                width="160%"
                height="160%"
              >
                {preset.dark ? (
                  <>
                    <feDropShadow
                      dx="0"
                      dy="0"
                      stdDeviation="4"
                      floodColor="#94a3b8"
                      floodOpacity={0.16}
                      result="glow"
                    />
                    <feDropShadow
                      dx="0"
                      dy="4"
                      stdDeviation="5"
                      floodColor="#000000"
                      floodOpacity={preset.shadowOpacity}
                      result="shadow"
                    />
                    <feMerge>
                      <feMergeNode in="glow" />
                      <feMergeNode in="shadow" />
                      <feMergeNode in="SourceGraphic" />
                    </feMerge>
                  </>
                ) : (
                  <feDropShadow
                    dx="0"
                    dy="4"
                    stdDeviation="5"
                    floodOpacity={preset.shadowOpacity}
                  />
                )}
              </filter>
            </defs>

            <style>{`
              .logo-node { cursor: pointer; }
              .cloud-tip-layer { opacity: 0; pointer-events: none; transition: opacity 0.12s ease; }
              .cloud-tip-layer[data-visible="true"] { opacity: 1; }
            `}</style>

            <rect width={width} height={height} fill="var(--canvas)" />

            <CanvasDecorations
              type={preset.decorations}
              width={width}
              height={height}
              seed={seed}
            />
            {preset.decorations === "edges" && logos.length >= 2 && (
              <g aria-hidden="true">
                {edges.map((edge) => (
                  <path
                    key={edge.key}
                    ref={(el) => {
                      if (el) edgeElsRef.current.set(edge.key, el);
                      else edgeElsRef.current.delete(edge.key);
                    }}
                    fill="none"
                    stroke="var(--muted)"
                    strokeWidth={1.2}
                    opacity={0.5}
                  />
                ))}
              </g>
            )}

            {logos.map((item) => {
              const radius = getRadius(item.count);
              const icon = renderedIcons.get(item.id) ?? item.icon;
              const chipFill = transparentChips
                ? "transparent"
                : chipFills.get(item.id) ??
                  (preset.dark ? PLATE_ON_DARK : PLATE_ON_LIGHT);

              return (
                <LogoNode
                  key={item.id}
                  item={item}
                  radius={radius}
                  icon={icon}
                  iconIsBlank={blankIconIds.has(item.id)}
                  chipFill={chipFill}
                  chipShape={chipShape}
                  transparentChips={transparentChips}
                  isDarkTheme={preset.dark}
                  setNodeRef={setNodeRef}
                  setMotionRef={setMotionRef}
                  onPointerEnter={(node) => {
                    handlePointerEnter(item.id);
                    showTooltip(node, item.name, item.count, radius);
                  }}
                  onPointerLeave={() => {
                    handlePointerLeave(item.id);
                    hideTooltip();
                  }}
                />
              );
            })}

            <CloudTooltip
              groupRef={tooltipRef}
              rectRef={tooltipRectRef}
              textRef={tooltipTextRef}
            />
          </svg>

          {isLoading && statusText && <StatusBadge text={statusText} progress={progress} />}
        </>
      )}
    </div>
  );
}

import { PLATE_DARK } from "../lib/color";
import type { ChipShape } from "../lib/presets";
import type { Logo } from "../schemas";

type LogoNodeProps = {
  item: Logo;
  radius: number;
  icon?: string;
  iconIsBlank: boolean;
  chipFill: string;
  chipShape: ChipShape;
  transparentChips: boolean;
  isDarkTheme: boolean;
  setNodeRef: (id: string, el: SVGGElement | null) => void;
  setMotionRef: (id: string, el: SVGGElement | null) => void;
  onPointerEnter: (node: SVGGElement) => void;
  onPointerLeave: () => void;
};

function chipPoints(radius: number): string {
  const outer = radius * 1.05;
  const height = (outer * Math.sqrt(3)) / 2;
  return [
    `${outer},0`,
    `${outer / 2},${height}`,
    `${-outer / 2},${height}`,
    `${-outer},0`,
    `${-outer / 2},${-height}`,
    `${outer / 2},${-height}`,
  ].join(" ");
}

function cookiePath(radius: number): string {
  // 9-lobe Material 3 Expressive scalloped cookie via cubic Beziers.
  const lobes = 9;
  const inner = radius * 0.84;
  const ctrl = radius * 1.16;
  const step = (Math.PI * 2) / lobes;
  const splay = step * 0.14;
  const startAngle = -Math.PI / 2 - step / 2;
  const parts: string[] = [];

  for (let i = 0; i < lobes; i++) {
    const a0 = startAngle + i * step;
    const a1 = startAngle + (i + 1) * step;
    if (i === 0) {
      parts.push(
        `M${(inner * Math.cos(a0)).toFixed(2)},${(inner * Math.sin(a0)).toFixed(2)}`
      );
    }
    const cp1x = (ctrl * Math.cos(a0 + splay)).toFixed(2);
    const cp1y = (ctrl * Math.sin(a0 + splay)).toFixed(2);
    const cp2x = (ctrl * Math.cos(a1 - splay)).toFixed(2);
    const cp2y = (ctrl * Math.sin(a1 - splay)).toFixed(2);
    const ex = (inner * Math.cos(a1)).toFixed(2);
    const ey = (inner * Math.sin(a1)).toFixed(2);
    parts.push(`C${cp1x},${cp1y} ${cp2x},${cp2y} ${ex},${ey}`);
  }
  parts.push("Z");
  return parts.join(" ");
}

export function LogoNode({
  item,
  radius,
  icon,
  iconIsBlank,
  chipFill,
  chipShape,
  transparentChips,
  isDarkTheme,
  setNodeRef,
  setMotionRef,
  onPointerEnter,
  onPointerLeave,
}: LogoNodeProps) {
  const imgSize = radius * 1.35;
  const darkChip = !transparentChips && chipFill === PLATE_DARK;
  // Semantic chip kind so a stored scene can adapt to any theme. The actual
  // fill colour is decided again at render time.
  const chipKind = transparentChips
    ? "transparent"
    : chipFill === PLATE_DARK
      ? "dark"
      : "auto";

  const stroke = transparentChips
    ? "transparent"
    : darkChip
      ? "rgba(255, 255, 255, 0.16)"
      : isDarkTheme
        ? "rgba(255, 255, 255, 0.35)"
        : "var(--line)";

  const chipProps = {
    fill: chipFill,
    stroke,
    strokeWidth: transparentChips ? 0 : 1,
    filter: "url(#logo-shadow)",
  };

  return (
    /* OUTER GROUP: D3 owns translate(x, y) */
    <g
      ref={(el) => setNodeRef(item.id, el)}
      className="logo-node"
      data-slug={item.slug}
      data-name={item.name}
      data-count={item.count}
      data-radius={radius}
      data-chip={chipKind}
      data-letter={item.name[0]?.toUpperCase() || "?"}
      onPointerEnter={(event) => onPointerEnter(event.currentTarget)}
      onPointerLeave={onPointerLeave}
    >
      {/* INNER GROUP: GSAP owns entrance & hover scale/opacity */}
      <g
        ref={(el) => setMotionRef(item.id, el)}
        className="logo-motion"
        style={{ transformOrigin: "0 0" }}
      >
        {/* Configurable chip shape */}
        {chipShape === "square" ? (
          <rect
            x={-radius}
            y={-radius}
            width={radius * 2}
            height={radius * 2}
            rx={radius * 0.22}
            {...chipProps}
          />
        ) : chipShape === "hexagon" ? (
          <polygon points={chipPoints(radius)} {...chipProps} />
        ) : chipShape === "cookie" ? (
          <path d={cookiePath(radius)} {...chipProps} />
        ) : (
          <circle cx={0} cy={0} r={radius} {...chipProps} />
        )}

        {/* Logo Image or Fallback Letter */}
        {icon && !iconIsBlank ? (
          <image
            href={icon}
            x={-imgSize / 2}
            y={-imgSize / 2}
            width={imgSize}
            height={imgSize}
            preserveAspectRatio="xMidYMid meet"
          >
            <title>{item.name}</title>
          </image>
        ) : (
          <text
            x={0}
            y={radius * 0.28}
            fontFamily="ui-sans-serif, system-ui, sans-serif"
            fontWeight="bold"
            fontSize={radius * 0.72}
            textAnchor="middle"
            fill={
              transparentChips
                ? "var(--ink)"
                : darkChip
                  ? "#f8fafc"
                  : "#64748b"
            }
          >
            {item.name[0]?.toUpperCase() || "?"}
          </text>
        )}
      </g>
    </g>
  );
}

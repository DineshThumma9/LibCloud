import { PLATE_DARK } from "../lib/color";
import type { Logo } from "../schemas";

type LogoNodeProps = {
  item: Logo;
  radius: number;
  icon?: string;
  iconIsBlank: boolean;
  chipFill: string;
  chipShape: "circle" | "square" | "hexagon";
  transparentChips: boolean;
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

export function LogoNode({
  item,
  radius,
  icon,
  iconIsBlank,
  chipFill,
  chipShape,
  transparentChips,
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

  const chipProps = {
    fill: chipFill,
    stroke: transparentChips ? "transparent" : "var(--line)",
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

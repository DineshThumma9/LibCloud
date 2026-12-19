import { CHIP_SHAPES, type ChipShape } from "../../lib/presets";
import { Dropdown, type DropdownOption } from "../Dropdown";

const COOKIE_GLYPH_PATH = (() => {
  const lobes = 9;
  const radius = 6.2;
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
        `M${(8 + inner * Math.cos(a0)).toFixed(2)},${(8 + inner * Math.sin(a0)).toFixed(2)}`
      );
    }
    const cp1x = (8 + ctrl * Math.cos(a0 + splay)).toFixed(2);
    const cp1y = (8 + ctrl * Math.sin(a0 + splay)).toFixed(2);
    const cp2x = (8 + ctrl * Math.cos(a1 - splay)).toFixed(2);
    const cp2y = (8 + ctrl * Math.sin(a1 - splay)).toFixed(2);
    const ex = (8 + inner * Math.cos(a1)).toFixed(2);
    const ey = (8 + inner * Math.sin(a1)).toFixed(2);
    parts.push(`C${cp1x},${cp1y} ${cp2x},${cp2y} ${ex},${ey}`);
  }
  return `${parts.join(" ")} Z`;
})();

function ShapeGlyph({ shape }: { shape: ChipShape }) {
  if (shape === "square") {
    return (
      <span className="flex h-4 w-4 items-center justify-center">
        <span className="h-3 w-3 rounded-[2px] border border-current" />
      </span>
    );
  }
  if (shape === "hexagon") {
    return (
      <span className="flex h-4 w-4 items-center justify-center">
        <svg viewBox="0 0 16 16" className="h-3.5 w-3.5" aria-hidden="true">
          <polygon
            points="8,1.5 13.6,4.75 13.6,11.25 8,14.5 2.4,11.25 2.4,4.75"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.2"
          />
        </svg>
      </span>
    );
  }
  if (shape === "cookie") {
    return (
      <span className="flex h-4 w-4 items-center justify-center">
        <svg viewBox="0 0 16 16" className="h-3.5 w-3.5" aria-hidden="true">
          <path
            d={COOKIE_GLYPH_PATH}
            fill="none"
            stroke="currentColor"
            strokeWidth="1.2"
          />
        </svg>
      </span>
    );
  }
  return (
    <span className="flex h-4 w-4 items-center justify-center">
      <span className="h-3 w-3 rounded-full border border-current" />
    </span>
  );
}

const SHAPE_OPTIONS: DropdownOption<ChipShape>[] = CHIP_SHAPES.map((shape) => ({
  value: shape.id,
  label: shape.label,
  description: shape.description,
  icon: <ShapeGlyph shape={shape.id} />,
}));

type ShapeDropdownProps = {
  value: ChipShape;
  onChange: (value: ChipShape) => void;
};

export function ShapeDropdown({ value, onChange }: ShapeDropdownProps) {
  return (
    <Dropdown
      label="Shape"
      value={value}
      options={SHAPE_OPTIONS}
      onChange={onChange}
      menuWidth="w-56"
    />
  );
}

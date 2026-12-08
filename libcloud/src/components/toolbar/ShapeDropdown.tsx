import { CHIP_SHAPES, type ChipShape } from "../../lib/presets";
import { Dropdown, type DropdownOption } from "../Dropdown";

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

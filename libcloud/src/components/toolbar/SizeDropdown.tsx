import { SIZE_LIST, type CanvasSize, type SizeId } from "../../lib/presets";
import { Dropdown, type DropdownOption } from "../Dropdown";

function SizeGlyph({ size }: { size: CanvasSize }) {
  const width = 15;
  const height = Math.max(5, Math.round((width * size.height) / size.width));
  return (
    <span className="flex h-4 w-4 items-center justify-center">
      <span
        className="rounded-[2px] border border-current"
        style={{ width, height }}
      />
    </span>
  );
}

const SIZE_OPTIONS: DropdownOption<SizeId>[] = SIZE_LIST.map((size) => ({
  value: size.id,
  label: `${size.label} · ${size.width}×${size.height}`,
  description: `Export at ${size.width}×${size.height}`,
  icon: <SizeGlyph size={size} />,
}));

type SizeDropdownProps = {
  value: SizeId;
  onChange: (value: SizeId) => void;
};

export function SizeDropdown({ value, onChange }: SizeDropdownProps) {
  return (
    <Dropdown
      label="Size"
      value={value}
      options={SIZE_OPTIONS}
      onChange={onChange}
      menuWidth="w-64"
    />
  );
}

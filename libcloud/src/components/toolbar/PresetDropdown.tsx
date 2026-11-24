import { PRESET_LIST, type Preset, type PresetId } from "../../lib/presets";
import { Dropdown, type DropdownOption } from "../Dropdown";

function PresetSwatch({ preset }: { preset: Preset }) {
  return (
    <span
      className="relative flex h-4 w-4 items-center justify-center overflow-hidden rounded-[4px] border border-line"
      style={{ background: preset.tokens.canvas }}
    >
      <span
        className="h-2 w-2 rounded-full"
        style={{ background: preset.tokens.accent }}
      />
    </span>
  );
}

const PRESET_OPTIONS: DropdownOption<PresetId>[] = PRESET_LIST.map((preset) => ({
  value: preset.id,
  label: preset.label,
  description: preset.description,
  icon: <PresetSwatch preset={preset} />,
}));

type PresetDropdownProps = {
  value: PresetId;
  onChange: (value: PresetId) => void;
};

export function PresetDropdown({ value, onChange }: PresetDropdownProps) {
  return (
    <Dropdown
      label="Preset"
      value={value}
      options={PRESET_OPTIONS}
      onChange={onChange}
      menuWidth="w-60"
    />
  );
}

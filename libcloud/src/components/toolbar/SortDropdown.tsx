import type { ReactNode } from "react";
import { ArrowDownWideNarrow, ArrowUpNarrowWide, Scale } from "lucide-react";
import { SORTS, type SortId } from "../../lib/presets";
import { Dropdown, type DropdownOption } from "../Dropdown";

const SORT_ICONS: Record<SortId, ReactNode> = {
  "most-used": <ArrowDownWideNarrow className="h-3.5 w-3.5" />,
  "least-used": <ArrowUpNarrowWide className="h-3.5 w-3.5" />,
  balanced: <Scale className="h-3.5 w-3.5" />,
};

const SORT_OPTIONS: DropdownOption<SortId>[] = SORTS.map((sort) => ({
  value: sort.id,
  label: sort.label,
  description: sort.description,
  icon: SORT_ICONS[sort.id],
}));

type SortDropdownProps = {
  value: SortId;
  onChange: (value: SortId) => void;
};

export function SortDropdown({ value, onChange }: SortDropdownProps) {
  return (
    <Dropdown
      label="Sort"
      value={value}
      options={SORT_OPTIONS}
      onChange={onChange}
      align="right"
      menuWidth="w-64"
    />
  );
}

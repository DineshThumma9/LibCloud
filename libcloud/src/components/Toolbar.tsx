import { useState } from "react";
import type { ShareAction } from "../hooks/useShare";
import {
  PRESETS,
  SIZES,
  type ChipShape,
  type PresetId,
  type SizeId,
  type SortId,
} from "../lib/presets";
import { ExportPopover } from "./toolbar/ExportPopover";
import { GitHubConnectButton } from "./toolbar/GitHubConnectButton";
import { PresetDropdown } from "./toolbar/PresetDropdown";
import { ScanControls } from "./toolbar/ScanControls";
import { SettingsPopover } from "./toolbar/SettingsPopover";
import { ShapeDropdown } from "./toolbar/ShapeDropdown";
import { SizeDropdown } from "./toolbar/SizeDropdown";
import { SortDropdown } from "./toolbar/SortDropdown";

type ToolbarProps = {
  username: string;
  token: string;
  maxCount: string;
  presetId: PresetId;
  sizeId: SizeId;
  sort: SortId;
  chipShape: ChipShape;
  isLoading: boolean;
  showMissingLogos: boolean;
  transparentChips: boolean;
  shareMarkdown?: string | null;
  onUsernameChange: (value: string) => void;
  onTokenChange: (value: string) => void;
  onMaxCountChange: (value: string) => void;
  onPresetChange: (value: PresetId) => void;
  onSizeChange: (value: SizeId) => void;
  onSortChange: (value: SortId) => void;
  onChipShapeChange: (value: ChipShape) => void;
  onToggleMissingLogos: () => void;
  onToggleTransparentChips: () => void;
  onGenerate: () => void;
  onAbort: () => void;
  onShare: (action: ShareAction) => void;
};

export function Toolbar({
  username,
  token,
  maxCount,
  presetId,
  sizeId,
  sort,
  chipShape,
  isLoading,
  showMissingLogos,
  transparentChips,
  shareMarkdown,
  onUsernameChange,
  onTokenChange,
  onMaxCountChange,
  onPresetChange,
  onSizeChange,
  onSortChange,
  onChipShapeChange,
  onToggleMissingLogos,
  onToggleTransparentChips,
  onGenerate,
  onAbort,
  onShare,
}: ToolbarProps) {
  const [openSettings, setOpenSettings] = useState(false);
  const [openExport, setOpenExport] = useState(false);

  const closeAll = () => {
    setOpenSettings(false);
    setOpenExport(false);
  };

  const toggleSettings = () => {
    setOpenSettings((prev) => !prev);
    setOpenExport(false);
  };

  const toggleExport = () => {
    setOpenExport((prev) => !prev);
    setOpenSettings(false);
  };

  const preset = PRESETS[presetId];
  const size = SIZES[sizeId];

  return (
    <section className="flex flex-col items-center gap-1.5 p-3">
      <div className="flex w-full flex-wrap items-center justify-center gap-2">
        <ScanControls
          username={username}
          maxCount={maxCount}
          isLoading={isLoading}
          onUsernameChange={onUsernameChange}
          onMaxCountChange={onMaxCountChange}
          onGenerate={onGenerate}
          onAbort={onAbort}
        />

        <PresetDropdown value={presetId} onChange={onPresetChange} />
        <SizeDropdown value={sizeId} onChange={onSizeChange} />
        <ShapeDropdown value={chipShape} onChange={onChipShapeChange} />
        <SortDropdown value={sort} onChange={onSortChange} />

        <div className="flex items-center gap-2">
          <SettingsPopover
            open={openSettings}
            token={token}
            showMissingLogos={showMissingLogos}
            transparentChips={transparentChips}
            onToggle={toggleSettings}
            onClose={closeAll}
            onTokenChange={onTokenChange}
            onToggleMissingLogos={onToggleMissingLogos}
            onToggleTransparentChips={onToggleTransparentChips}
            onGenerate={onGenerate}
          />

          <ExportPopover
            open={openExport}
            preset={preset}
            size={size}
            username={username}
            shareMarkdown={shareMarkdown}
            onToggle={toggleExport}
            onClose={closeAll}
            onShare={onShare}
          />

          <GitHubConnectButton />
        </div>
      </div>
    </section>
  );
}

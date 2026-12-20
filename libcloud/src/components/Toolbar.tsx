import { useState } from "react";
import type { ShareAction, ShareResult } from "../hooks/useShare";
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
  scanAll: boolean;
  githubAccessLabel: string;
  onScanAllChange: (value: boolean) => void;
  onGitHubAccess: () => void;
  maxCount: string;
  presetId: PresetId;
  sizeId: SizeId;
  sort: SortId;
  chipShape: ChipShape;
  isLoading: boolean;
  showMissingLogos: boolean;
  transparentChips: boolean;
  shareResult: ShareResult | null;
  copyResult: () => void;
  exportBusyAction: ShareAction | null;
  exportBlockedReason: string;
  partialResults: boolean;
  onUsernameChange: (value: string) => void;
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
  scanAll,
  githubAccessLabel,
  onScanAllChange,
  onGitHubAccess,
  maxCount,
  presetId,
  sizeId,
  sort,
  chipShape,
  isLoading,
  showMissingLogos,
  transparentChips,
  shareResult,
  copyResult,
  exportBusyAction,
  exportBlockedReason,
  partialResults,
  onUsernameChange,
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
    <section className="flex flex-col items-center gap-2 p-2.5 sm:gap-1.5 sm:p-3">
      <div className="flex w-full flex-col gap-2 sm:flex-row sm:flex-wrap sm:items-center sm:justify-center">
        <ScanControls
          username={username}
          maxCount={maxCount}
          scanAll={scanAll}
          onScanAllChange={onScanAllChange}
          isLoading={isLoading}
          isExporting={Boolean(exportBusyAction)}
          onUsernameChange={onUsernameChange}
          onMaxCountChange={onMaxCountChange}
          onGenerate={() => { if (!exportBusyAction) onGenerate(); }}
          onAbort={onAbort}
        />

        <div className="grid w-full grid-cols-2 gap-2 sm:contents">
          <PresetDropdown value={presetId} onChange={onPresetChange} />
          <SizeDropdown value={sizeId} onChange={onSizeChange} />
          <ShapeDropdown value={chipShape} onChange={onChipShapeChange} />
          <SortDropdown value={sort} onChange={onSortChange} />
        </div>

        <div className="flex w-full items-center gap-2 sm:contents">
          <SettingsPopover
            open={openSettings}
            showMissingLogos={showMissingLogos}
            transparentChips={transparentChips}
            onToggle={toggleSettings}
            onClose={closeAll}
            onToggleMissingLogos={onToggleMissingLogos}
            onToggleTransparentChips={onToggleTransparentChips}
          />

          <ExportPopover
            open={openExport}
            preset={preset}
            size={size}
            shareResult={shareResult}
            busyAction={exportBusyAction}
            blockedReason={exportBlockedReason}
            partialResults={partialResults}
            copyResult={copyResult}
            onToggle={toggleExport}
            onClose={closeAll}
            onShare={onShare}
          />

          <GitHubConnectButton label={githubAccessLabel} onClick={onGitHubAccess} />
        </div>
      </div>
    </section>
  );
}

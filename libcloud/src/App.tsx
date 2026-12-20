import { useEffect, useMemo, useRef, useState } from 'react'
import type { CSSProperties } from 'react'
import { Toaster } from 'sonner'
import { getOAuthStatus, type OAuthStatus } from './api'
import { GitHubAccessDialog } from './components/GitHubAccessDialog'
import { CloudCanvas } from './components/CloudCanvas'
import { Toolbar } from './components/Toolbar'
import { useCloudStream } from './hooks/useCloudStream'
import { useShare } from './hooks/useShare'
import { getChipFill, normalizeIcon } from './lib/color'
import { measureIconAppearance, setsEqual } from './lib/icon'
import { PRESETS, SIZES, presetCssVars, type ChipShape, type PresetId, type SizeId, type SortId } from './lib/presets'
import { useCloudStore } from './state'

const OAUTH_SCAN_KEY = 'libcloud.oauth-scan'

function readOAuthScan(): { username?: string; scanAll?: boolean } {
  try {
    const saved = JSON.parse(sessionStorage.getItem(OAUTH_SCAN_KEY) || '{}')
    return { username: typeof saved?.username === 'string' ? saved.username : '', scanAll: saved?.scanAll === true }
  } catch {
    return {}
  }
}

function App() {
  const [maxCount, setMaxCount] = useState<string>('100')
  const [username, setUsername] = useState<string>(() => readOAuthScan().username || '')
  const [scanAll, setScanAll] = useState(() => Boolean(readOAuthScan().scanAll))
  const [sort, setSort] = useState<SortId>('most-used')
  const [presetId, setPresetId] = useState<PresetId>('paper')
  const [sizeId, setSizeId] = useState<SizeId>('web')
  const [chipShape, setChipShape] = useState<ChipShape>('circle')
  const [showMissingLogos, setShowMissingLogos] = useState<boolean>(false)
  const [transparentChips, setTransparentChips] = useState<boolean>(false)
  const [token, setToken] = useState<string>('')
  const [oauth, setOAuth] = useState<OAuthStatus>({ enabled: false, connected: false })
  const [accessOpen, setAccessOpen] = useState(false)

  useEffect(() => {
    try { sessionStorage.removeItem(OAUTH_SCAN_KEY) } catch { /* Storage may be unavailable. */ }
    let active = true
    const refreshOAuthStatus = () => {
      getOAuthStatus().then((status) => { if (active) setOAuth(status) })
    }
    refreshOAuthStatus()
    window.addEventListener('pageshow', refreshOAuthStatus)
    return () => {
      active = false
      window.removeEventListener('pageshow', refreshOAuthStatus)
    }
  }, [])

  const logosMap = useCloudStore((s) => s.logos)
  const progress = useCloudStore((s) => s.progress)
  const scanUsername = progress.username || username
  const [layoutReady, setLayoutReady] = useState(false)
  const logos = useMemo(() => Array.from(logosMap.values()), [logosMap])
  const graphRef = useRef<SVGSVGElement | null>(null)

  const preset = PRESETS[presetId]
  const size = SIZES[sizeId]

  const maxLogos = useMemo(() => {
    const parsed = Number.parseInt(maxCount, 10)
    return Number.isFinite(parsed) ? Math.min(500, Math.max(1, parsed)) : 100
  }, [maxCount])

  const visibleLogos = useMemo(() => {
    const filtered = showMissingLogos ? logos : logos.filter((l) => Boolean(l.icon))
    const sorted = [...filtered].sort((a, b) => {
      const diff = sort === 'least-used' ? a.count - b.count : b.count - a.count
      return diff !== 0 ? diff : a.name.localeCompare(b.name)
    })
    return sorted.slice(0, maxLogos)
  }, [logos, maxLogos, showMissingLogos, sort])

  const renderedIcons = useMemo(() => {
    const icons = new Map<string, string>()
    for (const logo of visibleLogos) {
      const preferred = preset.dark
        ? (logo.icon_dark || logo.icon)
        : (logo.icon_light || logo.icon)
      if (preferred) icons.set(logo.id, normalizeIcon(preferred) ?? preferred)
    }
    return icons
  }, [visibleLogos, preset.dark])

  const [measuredLightIds, setMeasuredLightIds] = useState<Set<string>>(
    () => new Set()
  )
  const [blankIconIds, setBlankIconIds] = useState<Set<string>>(
    () => new Set()
  )

  const [measuredIcons, setMeasuredIcons] = useState<Map<string, string> | null>(null)

  useEffect(() => {
    let cancelled = false
    const entries: { id: string; icon: string }[] = []
    for (const logo of visibleLogos) {
      const icon = renderedIcons.get(logo.id) ?? logo.icon
      if (icon) entries.push({ id: logo.id, icon })
    }
    if (entries.length === 0) {
      setMeasuredLightIds(new Set())
      setBlankIconIds(new Set())
      setMeasuredIcons(renderedIcons)
      return
    }

    void (async () => {
      const lightIds = new Set<string>()
      const blankIds = new Set<string>()
      await Promise.all(
        entries.map(async ({ id, icon }) => {
          const appearance = await measureIconAppearance(icon)
          if (appearance.isLight) lightIds.add(id)
          if (appearance.isBlank) blankIds.add(id)
        })
      )
      if (!cancelled) {
        setMeasuredLightIds((previous) =>
          setsEqual(previous, lightIds) ? previous : lightIds
        )
        setBlankIconIds((previous) =>
          setsEqual(previous, blankIds) ? previous : blankIds
        )
        setMeasuredIcons(renderedIcons)
      }
    })()

    return () => {
      cancelled = true
    }
  }, [visibleLogos, renderedIcons])

  const chipFills = useMemo(() => {
    const fills = new Map<string, string>()
    for (const logo of visibleLogos) {
      fills.set(
        logo.id,
        getChipFill(
          renderedIcons.get(logo.id),
          preset.dark,
          measuredLightIds.has(logo.id)
        )
      )
    }
    return fills
  }, [visibleLogos, renderedIcons, preset.dark, measuredLightIds])

  const { isLoading, statusText, rateLimited, handleGenerate, abortStream } = useCloudStream({
    username,
    token,
    scanAll,
  })

  useEffect(() => {
    if (rateLimited) setAccessOpen(true)
  }, [rateLimited])

  const exportBlockedReason = isLoading
    ? 'Wait for repository scanning and logo resolution to finish.'
    : visibleLogos.length === 0
      ? 'Generate a cloud before exporting.'
      : !layoutReady || measuredIcons !== renderedIcons
        ? 'Finishing the cloud layout…'
        : ''
  const partialResults = !isLoading && visibleLogos.length > 0 && (progress.phase !== 'complete' || rateLimited)

  const { share, shareResult, copyResult, busyAction } = useShare({
    graphRef,
    username: scanUsername,
    preset,
    size,
    sort,
    maxLogos,
    chipShape,
    seed: scanUsername || 'libcloud',
    logos: visibleLogos,
    blankIconIds,
    transparentChips,
    blockedReason: exportBlockedReason,
  })

  useEffect(() => {
    const root = document.documentElement
    for (const [name, value] of Object.entries(presetCssVars(preset))) {
      root.style.setProperty(name, value)
    }
    document
      .querySelector('meta[name="theme-color"]')
      ?.setAttribute('content', preset.tokens.canvas)
  }, [preset])

  return (
    <div
      data-theme={preset.id}
      style={presetCssVars(preset) as CSSProperties}
      className="flex min-h-dvh flex-col bg-canvas text-ink transition-colors duration-200 sm:h-dvh sm:min-h-0 sm:overflow-hidden"
    >
      <Toaster richColors position="top-right" theme={preset.dark ? 'dark' : 'light'} />

      <Toolbar
        username={username}
        scanAll={scanAll}
        onScanAllChange={setScanAll}
        githubAccessLabel={token.trim() ? 'Token added' : oauth.connected ? 'GitHub connected' : 'GitHub access'}
        onGitHubAccess={() => setAccessOpen(true)}
        maxCount={maxCount}
        presetId={presetId}
        sizeId={sizeId}
        sort={sort}
        chipShape={chipShape}
        isLoading={isLoading}
        showMissingLogos={showMissingLogos}
        transparentChips={transparentChips}
        shareResult={shareResult}
        copyResult={copyResult}
        exportBusyAction={busyAction}
        exportBlockedReason={exportBlockedReason}
        partialResults={partialResults}
        onUsernameChange={setUsername}
        onMaxCountChange={setMaxCount}
        onPresetChange={setPresetId}
        onSizeChange={setSizeId}
        onSortChange={setSort}
        onChipShapeChange={setChipShape}
        onShare={share}
        onToggleMissingLogos={() => setShowMissingLogos(!showMissingLogos)}
        onToggleTransparentChips={() => setTransparentChips(!transparentChips)}
        onGenerate={() => handleGenerate()}
        onAbort={abortStream}
      />

      {accessOpen && (
        <GitHubAccessDialog
          oauth={oauth}
          token={token}
          rateLimited={rateLimited}
          isLoading={isLoading || Boolean(busyAction)}
          onClose={() => setAccessOpen(false)}
          onDisconnect={() => setOAuth((previous) => ({ ...previous, connected: false }))}
          onConnect={() => {
            try { sessionStorage.setItem(OAUTH_SCAN_KEY, JSON.stringify({ username, scanAll })) } catch { /* Sign-in still works. */ }
          }}
          onApply={(nextToken, retry) => {
            setToken(nextToken)
            setAccessOpen(false)
            if (retry) handleGenerate(nextToken)
          }}
        />
      )}

      {rateLimited && !isLoading && (
        <div className="mx-auto flex max-w-[calc(100%-2rem)] items-center gap-2 rounded-lg border border-line bg-surface px-3 py-2 text-xs text-muted" role="status">
          GitHub quota reached. Results may be incomplete.
          <button type="button" className="font-medium text-accent hover:underline cursor-pointer" onClick={() => setAccessOpen(true)}>Manage access</button>
        </div>
      )}

      <CloudCanvas
        logos={visibleLogos}
        renderedIcons={renderedIcons}
        blankIconIds={blankIconIds}
        chipFills={chipFills}
        preset={preset}
        size={size}
        sort={sort}
        transparentChips={transparentChips}
        chipShape={chipShape}
        isLoading={isLoading}
        statusText={statusText}
        seed={scanUsername || 'libcloud'}
        graphRef={graphRef}
        onLayoutReadyChange={setLayoutReady}
      />

      <section id="spacer" className="border-t border-line"></section>
    </div>
  )
}

export default App

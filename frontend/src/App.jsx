import { useState, useEffect } from 'react'
import UploadZone from './components/UploadZone'
import ManualEntry from './components/ManualEntry'
import Results from './components/Results'

const API_BASE = import.meta.env.DEV ? '' : '' // proxy in dev

const BASELINE_COLUMNS_STORAGE_KEY = 'tpcf_baseline_column_indices'

function loadBaselineColumnIndices() {
  try {
    const s = localStorage.getItem(BASELINE_COLUMNS_STORAGE_KEY)
    if (s) {
      const a = JSON.parse(s)
      if (Array.isArray(a) && a.every((n) => Number.isInteger(n))) return a
    }
  } catch (_) {}
  return []
}

// Extra baseline table columns from inspect file (index order) — fallback when none saved
const BASELINE_EXTRA_COLUMN_INDICES = [29, 6, 5, 19, 16, 17, 12, 36, 31]

export default function App() {
  const [result, setResult] = useState(null) // kept for backward compat; last result = result
  const [results, setResults] = useState([]) // all rounds stacked: [ round1, round2, ... ]
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)
  const [inputMode, setInputMode] = useState('upload') // 'upload' | 'manual'
  const [pendingFile, setPendingFile] = useState(null)
  const [inspectResult, setInspectResult] = useState(null)
  const [inspectLoading, setInspectLoading] = useState(false)
  const [hittingSurface, setHittingSurface] = useState('mat') // 'mat' | 'turf'; mat adds +400 rpm
  const [heads, setHeads] = useState([])
  const [headsLoading, setHeadsLoading] = useState(false)
  const [selectedHead, setSelectedHead] = useState(null) // { brand, model, categoryName, id?, ... } or null
  const [selectedBrand, setSelectedBrand] = useState('') // brand first, then pick model
  const [initialGamer, setInitialGamer] = useState({
    head: { brand: '', model: '' },
    shaft: { brand: '', flex: '', model: '' },
    clubSpeedMph: '',
  })
  const [shaftProfiles, setShaftProfiles] = useState([]) // { company, shaft_name, flex, index, ... }[]
  const [baselineLocked, setBaselineLocked] = useState(false) // true once gamer/baseline is set — locked for the session (no Edit)
  const [completedRoundsCount, setCompletedRoundsCount] = useState(0) // 0 = no results yet, 1 = viewing Round 1, etc.
  const [nextRoundHead, setNextRoundHead] = useState(null) // head to pre-fill for next upload when user clicks "Use for next round"
  const [nextRoundShaft, setNextRoundShaft] = useState({ brand: '', flex: '', model: '' }) // optional shaft for next round (e.g. when not using TrackMan tags)
  const [baselineShotsCollapsed, setBaselineShotsCollapsed] = useState(false) // hide shot rows to save space
  const [excludedBaselineShotIndices, setExcludedBaselineShotIndices] = useState(() => new Set()) // indices of shots to exclude from baseline
  const [baselineColumnIndices, setBaselineColumnIndicesState] = useState(loadBaselineColumnIndices) // persisted; same data points for every club/session

  // Heads the player said they didn't like — exclude from recommendation panels
  const [dislikedHeadIds, setDislikedHeadIds] = useState(() => new Set()) // Set of "brand|model"
  const [fittingPhase, setFittingPhase] = useState('heads') // 'heads' | 'shafts'
  const [backendReachable, setBackendReachable] = useState(null) // null = not checked, true/false after health check

  function headKey(h) {
    return `${(h?.brand ?? '').toString().trim()}|${(h?.model ?? '').toString().trim()}`
  }
  function onHeadDisliked(head) {
    if (head && (head.brand || head.model)) setDislikedHeadIds((prev) => new Set(prev).add(headKey(head)))
  }

  function setBaselineColumnIndices(next) {
    setBaselineColumnIndicesState(next)
    try {
      localStorage.setItem(BASELINE_COLUMNS_STORAGE_KEY, JSON.stringify(next))
    } catch (_) {}
  }

  // New upload: reset shot exclusions for new dataset; keep gamer locked until user clicks Edit
  useEffect(() => {
    setExcludedBaselineShotIndices(new Set())
  }, [results])

  const headBrands = [...new Set(heads.map((h) => h.brand).filter(Boolean))].sort()
  const headModelsForBrand = (brand) =>
    brand ? heads.filter((h) => h.brand === brand).sort((a, b) => (a.model || '').localeCompare(b.model || '')) : []
  const shaftBrands = [...new Set(shaftProfiles.map((p) => p.company).filter(Boolean))].sort()
  const shaftFlexesForBrand = (brand) =>
    brand ? [...new Set(shaftProfiles.filter((p) => p.company === brand).map((p) => p.flex).filter(Boolean))].sort() : []
  const shaftModelsForBrandFlex = (brand, flex) =>
    brand && flex
      ? shaftProfiles
          .filter((p) => p.company === brand && p.flex === flex)
          .map((p) => p.shaft_name)
          .filter(Boolean)
          .filter((v, i, a) => a.indexOf(v) === i)
          .sort()
      : []

  const activeBrand = selectedHead ? selectedHead.brand : selectedBrand
  const modelsForBrand = headModelsForBrand(activeBrand)

  // Check backend is reachable (avoid generic "Failed to fetch")
  useEffect(() => {
    let cancelled = false
    fetch(`${API_BASE}/api/health`)
      .then((res) => { if (!cancelled) setBackendReachable(res.ok) })
      .catch(() => { if (!cancelled) setBackendReachable(false) })
    return () => { cancelled = true }
  }, [])

  // Load shaft profiles for gamer dropdowns
  useEffect(() => {
    let cancelled = false
    fetch(`${API_BASE}/api/shaft-profiles?limit=500`)
      .then((res) => res.json().catch(() => []))
      .then((data) => {
        if (!cancelled && Array.isArray(data)) setShaftProfiles(data)
      })
    return () => { cancelled = true }
  }, [])
  useEffect(() => {
    let cancelled = false
    setHeadsLoading(true)
    fetch(`${API_BASE}/api/heads`)
      .then((res) => res.json().catch(() => []))
      .then((data) => {
        if (!cancelled && Array.isArray(data)) setHeads(data)
      })
      .finally(() => { if (!cancelled) setHeadsLoading(false) })
    return () => { cancelled = true }
  }, [])

  // Refetch heads and shafts from backend (e.g. after sheet changes). Used when clicking Get recommendations.
  function refreshHeadsAndShafts() {
    fetch(`${API_BASE}/api/shaft-profiles?limit=500`)
      .then((res) => res.json().catch(() => []))
      .then((data) => { if (Array.isArray(data)) setShaftProfiles(data) })
    setHeadsLoading(true)
    fetch(`${API_BASE}/api/heads`)
      .then((res) => res.json().catch(() => []))
      .then((data) => { if (Array.isArray(data)) setHeads(data) })
      .finally(() => setHeadsLoading(false))
  }

  async function handleInspect(file) {
    if (!file) return
    setInspectResult(null)
    setInspectLoading(true)
    try {
      const form = new FormData()
      form.append('file', file)
      const res = await fetch(`${API_BASE}/api/inspect-columns`, { method: 'POST', body: form })
      if (!res.ok) {
        const data = await res.json().catch(() => ({}))
        throw new Error(data.detail || res.statusText)
      }
      const data = await res.json()
      setInspectResult(data)
    } catch (e) {
      setInspectResult({ error: e.message })
    } finally {
      setInspectLoading(false)
    }
  }

  async function handleUpload(file) {
    setError(null)
    setInspectResult(null)
    setLoading(true)
    // Refresh heads/shafts from sheet so dropdowns and recommendations use latest data (like a refresh)
    refreshHeadsAndShafts()
    try {
      const form = new FormData()
      form.append('file', file)
      form.append('hitting_surface', hittingSurface)
      if (baselineColumnIndices.length > 0) {
        form.append('baseline_column_indices', baselineColumnIndices.join(','))
      }
      const res = await fetch(`${API_BASE}/api/upload`, {
        method: 'POST',
        body: form,
      })
      if (!res.ok) {
        const data = await res.json().catch(() => ({}))
        throw new Error(data.detail || res.statusText)
      }
      const data = await res.json()
      const nextHead = nextRoundHead || selectedHead || (initialGamer.head?.brand || initialGamer.head?.model ? heads.find((h) => (h.brand || '').trim() === (initialGamer.head?.brand || '').trim() && (h.model || '').trim() === (initialGamer.head?.model || '').trim()) || null : null)
      const roundHead = nextHead
      const roundShaft = (nextRoundHead && (nextRoundShaft.brand || nextRoundShaft.flex || nextRoundShaft.model)) ? { ...nextRoundShaft } : { ...initialGamer.shaft }
      if (nextRoundHead) {
        setSelectedHead(nextRoundHead)
        setNextRoundHead(null)
        setNextRoundShaft({ brand: '', flex: '', model: '' })
      }
      setResult(data)
      const payload = { ...data, roundHead: roundHead || null, roundShaft }
      setResults((prev) => {
        if (nextRoundHead) return [...prev, payload]
        if (prev.length > 0) return [...prev.slice(0, -1), payload]
        return [payload]
      })
      if (nextRoundHead) setCompletedRoundsCount((c) => c + 1)
    } catch (e) {
      setError(e.message)
      setResult(null)
    } finally {
      setLoading(false)
    }
  }

  async function handleManualSubmit(shots) {
    setError(null)
    setLoading(true)
    refreshHeadsAndShafts()
    try {
      const res = await fetch(`${API_BASE}/api/manual`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          shots,
          hitting_surface: hittingSurface,
        }),
      })
      if (!res.ok) {
        const data = await res.json().catch(() => ({}))
        throw new Error(data.detail || res.statusText)
      }
      const data = await res.json()
      const nextHead = nextRoundHead || selectedHead || (initialGamer.head?.brand || initialGamer.head?.model ? heads.find((h) => (h.brand || '').trim() === (initialGamer.head?.brand || '').trim() && (h.model || '').trim() === (initialGamer.head?.model || '').trim()) || null : null)
      const roundHead = nextHead
      const roundShaft = (nextRoundHead && (nextRoundShaft.brand || nextRoundShaft.flex || nextRoundShaft.model)) ? { ...nextRoundShaft } : { ...initialGamer.shaft }
      if (nextRoundHead) {
        setSelectedHead(nextRoundHead)
        setNextRoundHead(null)
        setNextRoundShaft({ brand: '', flex: '', model: '' })
      }
      setResult(data)
      const payload = { ...data, roundHead: roundHead || null, roundShaft }
      setResults((prev) => {
        if (nextRoundHead) return [...prev, payload]
        if (prev.length > 0) return [...prev.slice(0, -1), payload]
        return [payload]
      })
      if (nextRoundHead) setCompletedRoundsCount((c) => c + 1)
    } catch (e) {
      setError(e.message)
      setResult(null)
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="min-h-screen">
      <header className="border-b border-slate-800 bg-slate-900/50">
        <div className="mx-auto max-w-4xl px-4 py-4">
          <h1 className="font-semibold tracking-tight text-turf-400">
            Tour Proven Club Fitter
          </h1>
          <p className="mt-0.5 text-sm text-slate-400">
            TrackMan or Foresight — data-driven iron shaft fitting
          </p>
        </div>
      </header>

      <main className="mx-auto max-w-4xl px-4 py-8">
        {backendReachable === false && (
          <div className="mb-4 rounded-lg border border-amber-800 bg-amber-950/40 px-4 py-3 text-sm text-amber-200">
            <strong>Backend not running.</strong> Start the backend first (e.g. run <code className="rounded bg-slate-800 px-1">Start backend.bat</code> in the <code className="rounded bg-slate-800 px-1">backend</code> folder), then refresh this page.
          </div>
        )}
        {/* Summary tab: all rounds stacked with head/shaft on left, summary data, best value = green (highest for now) */}
        {results.length > 0 && (() => {
          const CORE_KEYS = ['club_speed', 'ball_speed', 'smash', 'launch_angle', 'spin_rate', 'carry', 'descent_angle']
          const CORE_LABELS = ['Club (mph)', 'Ball (mph)', 'Smash', 'Launch (°)', 'Spin (rpm)', 'Carry (yd)', 'Descent (°)']
          const firstSession = results[0]?.session
          const extraOrder = (firstSession?.column_order?.length > 0) ? firstSession.column_order : BASELINE_EXTRA_COLUMN_INDICES
          const columnLabels = firstSession?.column_labels || {}
          const extraLabel = (idx) => columnLabels[idx] ?? columnLabels[String(idx)] ?? `Col ${idx}`
          const hasExtra = firstSession && typeof columnLabels === 'object' && Object.keys(columnLabels).length > 0
          const extraVal = (shot, idx) => shot.extra_by_index?.[idx] ?? shot.extra_by_index?.[String(idx)]

          const rows = results.map((roundData, i) => {
            const shots = roundData.session?.shots || []
            const n = shots.length
            const sum = (key) => shots.reduce((a, s) => a + (Number(s[key]) || 0), 0)
            const avg = (key) => (n ? sum(key) / n : null)
            const roundLabel = i === 0 ? 'Baseline' : `Round ${i + 1}`
            const headLabel = roundData.roundHead && (roundData.roundHead.brand || roundData.roundHead.model)
              ? [roundData.roundHead.brand, roundData.roundHead.model].filter(Boolean).join(' ')
              : '—'
            const shaftLabel = roundData.roundShaft && (roundData.roundShaft.brand || roundData.roundShaft.flex || roundData.roundShaft.model)
              ? [roundData.roundShaft.brand, roundData.roundShaft.flex, roundData.roundShaft.model].filter(Boolean).join(' ')
              : '—'
            const coreValues = CORE_KEYS.map((k) => avg(k))
            const extraValues = extraOrder.map((idx) => {
              const vals = shots.map((s) => extraVal(s, idx)).filter((v) => v != null && !Number.isNaN(Number(v)))
              return vals.length ? vals.reduce((a, v) => a + Number(v), 0) / vals.length : null
            })
            return {
              roundLabel,
              headLabel,
              shaftLabel,
              coreValues,
              extraValues,
              key: `summary-${i}-${roundData.session?.shots?.length ?? 0}`,
            }
          })

          const numCore = CORE_KEYS.length
          const numExtra = extraOrder.length
          const coreMaxIndex = (colIdx) => {
            const vals = rows.map((r) => r.coreValues[colIdx]).map((v) => (v != null && !Number.isNaN(Number(v)) ? Number(v) : -Infinity))
            const max = Math.max(...vals)
            if (!Number.isFinite(max) || max === -Infinity) return []
            return rows.map((_, i) => i).filter((i) => vals[i] === max)
          }
          const extraMaxIndex = (colIdx) => {
            const vals = rows.map((r) => r.extraValues[colIdx]).map((v) => (v != null && !Number.isNaN(Number(v)) ? Number(v) : -Infinity))
            const max = Math.max(...vals)
            if (!Number.isFinite(max) || max === -Infinity) return []
            return rows.map((_, i) => i).filter((i) => vals[i] === max)
          }

          return (
            <div className="mb-6 rounded-lg border border-slate-700 bg-slate-900/30 p-4">
              <h2 className="mb-3 text-sm font-semibold uppercase tracking-wider text-slate-400">Summary</h2>
              <div className="overflow-x-auto">
                <table className="w-full min-w-[640px] text-left text-xs">
                  <thead className="border-b border-slate-700 text-slate-400">
                    <tr>
                      <th className="pb-2 pr-4 font-medium">Round</th>
                      <th className="pb-2 pr-4 font-medium">Head</th>
                      <th className="pb-2 pr-4 font-medium">Shaft</th>
                      {CORE_LABELS.map((l, j) => (
                        <th key={j} className="pb-2 pr-3 font-medium">{l}</th>
                      ))}
                      {hasExtra && extraOrder.map((idx) => (
                        <th key={idx} className="pb-2 pr-3 font-medium">{extraLabel(idx)}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {rows.map((row, rowIdx) => (
                      <tr key={row.key} className="border-b border-slate-800/80">
                        <td className="py-2 pr-4 font-medium text-slate-300">{row.roundLabel}</td>
                        <td className="py-2 pr-4 text-slate-300">{row.headLabel}</td>
                        <td className="py-2 pr-4 text-slate-300">{row.shaftLabel}</td>
                        {row.coreValues.map((val, colIdx) => {
                          const isBest = coreMaxIndex(colIdx).includes(rowIdx)
                          const display = val != null ? (colIdx === 2 ? Number(val).toFixed(2) : colIdx === 4 ? Math.round(Number(val)).toLocaleString() : colIdx === 5 ? Math.round(Number(val)) : Number(val).toFixed(1)) : '—'
                          return (
                            <td key={colIdx} className={`py-2 pr-3 font-mono ${isBest ? 'bg-emerald-900/40 text-emerald-300 font-medium' : 'text-slate-300'}`}>
                              {display}
                            </td>
                          )
                        })}
                        {hasExtra && row.extraValues.map((val, colIdx) => {
                          const isBest = extraMaxIndex(colIdx).includes(rowIdx)
                          const display = val != null ? (Number(val) === Math.round(Number(val)) ? Number(val) : Number(val).toFixed(2)) : '—'
                          return (
                            <td key={colIdx} className={`py-2 pr-3 font-mono ${isBest ? 'bg-emerald-900/40 text-emerald-300 font-medium' : 'text-slate-300'}`}>
                              {display}
                            </td>
                          )
                        })}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )
        })()}

        <div className="mb-3 flex flex-wrap items-center gap-3 border-b border-slate-800 pb-3">
          <div className="flex gap-1">
            <button
              type="button"
              onClick={() => { setInputMode('upload'); setError(null) }}
              className={`rounded px-2 py-1 text-xs font-medium ${inputMode === 'upload' ? 'bg-turf-600 text-white' : 'bg-slate-800 text-slate-400 hover:text-slate-200'}`}
            >
              Upload file
            </button>
            <button
              type="button"
              onClick={() => { setInputMode('manual'); setError(null) }}
              className={`rounded px-2 py-1 text-xs font-medium ${inputMode === 'manual' ? 'bg-turf-600 text-white' : 'bg-slate-800 text-slate-400 hover:text-slate-200'}`}
            >
              Enter manually
            </button>
          </div>
          {(inputMode === 'upload' || inputMode === 'manual') && (
            <span className="flex items-center gap-2 text-xs text-slate-500">
              Surface:
              <label className="flex cursor-pointer items-center gap-1">
                <input type="radio" name="hitting_surface" checked={hittingSurface === 'turf'} onChange={() => setHittingSurface('turf')} className="rounded border-slate-600 bg-slate-800 text-turf-500" />
                <span className="text-slate-400">Turf</span>
              </label>
              <label className="flex cursor-pointer items-center gap-1">
                <input type="radio" name="hitting_surface" checked={hittingSurface === 'mat'} onChange={() => setHittingSurface('mat')} className="rounded border-slate-600 bg-slate-800 text-turf-500" />
                <span className="text-slate-400">Mat (+400 rpm)</span>
              </label>
            </span>
          )}
        </div>

        <div className="relative mb-4 rounded-lg border border-slate-800 bg-slate-900/40 p-3">
          {baselineLocked && (
            <p className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-500">Baseline</p>
          )}
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-xs font-medium text-slate-500">Gamer / Baseline</span>
              <span className="text-xs text-slate-500">Set current club — head and shaft via brand → model / flex → model. Everything else is compared to this.</span>
            </div>
            <div className="flex items-center gap-2">
              {baselineLocked ? (
                <>
                  <span className="inline-flex items-center rounded bg-turf-700/60 px-3 py-1.5 text-xs font-medium text-turf-200">
                    Gamer Set
                  </span>
                  <button
                    type="button"
                    onClick={() => setBaselineLocked(false)}
                    className="rounded px-2 py-0.5 text-xs font-medium text-slate-400 hover:bg-slate-700 hover:text-slate-200"
                    aria-label="Edit gamer"
                  >
                    Edit
                  </button>
                </>
              ) : (
                <button
                  type="button"
                  onClick={() => {
                    const hasShaft = (initialGamer.shaft.brand || '').trim() || (initialGamer.shaft.model || '').trim() || (initialGamer.shaft.flex || '').trim()
                    if (hasShaft) setBaselineLocked(true)
                  }}
                  className="rounded bg-turf-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-turf-500"
                >
                  Set Current Gamer
                </button>
              )}
            </div>
          </div>

          {baselineLocked ? (
            <>
              <div className="rounded border border-slate-700/80 bg-slate-800/40 px-3 py-2 text-sm text-slate-200">
                <span className="text-slate-500">Head:</span>{' '}
                {[initialGamer.head.brand, initialGamer.head.model].filter(Boolean).join(' ') || '—'}
                <span className="mx-2 text-slate-600">·</span>
                <span className="text-slate-500">Shaft:</span>{' '}
                {[initialGamer.shaft.brand, initialGamer.shaft.flex, initialGamer.shaft.model].filter(Boolean).join(' ') || '—'}
              </div>

              {results.length > 0 && results[0].session?.shots?.length > 0 && (() => {
                const shots = results[0].session.shots
                const columnLabels = results[0].session.column_labels || {}
                const extraColumnOrder = (results[0].session.column_order && results[0].session.column_order.length > 0)
                  ? results[0].session.column_order
                  : BASELINE_EXTRA_COLUMN_INDICES
                const excludedSet = excludedBaselineShotIndices
                const includedShots = shots.filter((_, i) => !excludedSet.has(i))
                const sum = (key) => includedShots.reduce((a, s) => a + (Number(s[key]) || 0), 0)
                const avg = (key) => (includedShots.length ? sum(key) / includedShots.length : null)
                const extraVal = (shot, idx) => shot.extra_by_index?.[idx] ?? shot.extra_by_index?.[String(idx)]
                const extraLabel = (idx) => columnLabels[idx] ?? columnLabels[String(idx)] ?? `Col ${idx}`
                const hasExtra = (typeof columnLabels === 'object' && columnLabels !== null && Object.keys(columnLabels).length > 0) || (shots[0]?.extra_by_index && Object.keys(shots[0].extra_by_index).length > 0)
                const summary = {
                  count: includedShots.length,
                  excluded: excludedSet.size,
                  avg_club_speed: avg('club_speed'),
                  avg_ball_speed: avg('ball_speed'),
                  avg_smash: avg('smash'),
                  avg_launch: avg('launch_angle'),
                  avg_spin: avg('spin_rate'),
                  avg_carry: avg('carry'),
                  avg_descent: avg('descent_angle'),
                  avg_extra: extraColumnOrder.map((idx) => {
                    const vals = includedShots.map((s) => extraVal(s, idx)).filter((v) => v != null && !Number.isNaN(Number(v)))
                    return vals.length ? vals.reduce((a, v) => a + Number(v), 0) / vals.length : null
                  }),
                }
                return (
                  <div className="mt-3">
                    <div className="flex flex-wrap items-center justify-between gap-2 mb-1">
                      <span className="text-xs font-medium text-slate-400">Baseline shot data</span>
                      <button
                        type="button"
                        onClick={() => setBaselineShotsCollapsed((c) => !c)}
                        className="text-xs font-medium text-turf-400 hover:underline"
                      >
                        {baselineShotsCollapsed ? 'Show shot data' : 'Hide shot data'}
                      </button>
                    </div>
                    <div className="overflow-x-auto max-h-[40vh] overflow-y-auto rounded border border-slate-700/80">
                      <table className="w-full min-w-[520px] text-left text-xs">
                        <thead className="sticky top-0 z-10 border-b border-slate-700 bg-slate-900/80 text-slate-400">
                          <tr>
                            <th className="pb-1.5 pr-2 w-8 font-medium">Exclude</th>
                            <th className="pb-1.5 pr-2 font-medium">Club (mph)</th>
                            <th className="pb-1.5 pr-2 font-medium">Ball (mph)</th>
                            <th className="pb-1.5 pr-2 font-medium">Smash</th>
                            <th className="pb-1.5 pr-2 font-medium">Launch (°)</th>
                            <th className="pb-1.5 pr-2 font-medium">Spin (rpm)</th>
                            <th className="pb-1.5 pr-2 font-medium">Carry (yd)</th>
                            <th className="pb-1.5 pr-2 font-medium">Descent (°)</th>
                            {hasExtra && extraColumnOrder.map((idx) => (
                              <th key={idx} className="pb-1.5 pr-2 font-medium">{extraLabel(idx)}</th>
                            ))}
                          </tr>
                        </thead>
                        <tbody>
                          {!baselineShotsCollapsed && shots.map((s, i) => (
                            <tr
                              key={i}
                              className={`border-b border-slate-800/80 ${excludedSet.has(i) ? 'bg-slate-800/60 opacity-60' : ''}`}
                            >
                              <td className="py-1 pr-2">
                                <label className="flex cursor-pointer items-center justify-center">
                                  <input
                                    type="checkbox"
                                    checked={excludedSet.has(i)}
                                    onChange={() => {
                                      setExcludedBaselineShotIndices((prev) => {
                                        const next = new Set(prev)
                                        if (next.has(i)) next.delete(i)
                                        else next.add(i)
                                        return next
                                      })
                                    }}
                                    className="rounded border-slate-600 bg-slate-800 text-turf-500 focus:ring-turf-500"
                                  />
                                </label>
                              </td>
                              <td className="py-1 pr-2 font-mono text-slate-300">{s.club_speed != null ? Number(s.club_speed).toFixed(1) : '—'}</td>
                              <td className="py-1 pr-2 font-mono text-slate-300">{s.ball_speed != null ? Number(s.ball_speed).toFixed(1) : '—'}</td>
                              <td className="py-1 pr-2 font-mono text-slate-300">{s.smash != null ? Number(s.smash).toFixed(2) : '—'}</td>
                              <td className="py-1 pr-2 font-mono text-slate-300">{s.launch_angle != null ? Number(s.launch_angle).toFixed(1) : '—'}</td>
                              <td className="py-1 pr-2 font-mono text-slate-300">{s.spin_rate != null ? Math.round(Number(s.spin_rate)).toLocaleString() : '—'}</td>
                              <td className="py-1 pr-2 font-mono text-slate-300">{s.carry != null ? Math.round(Number(s.carry)) : '—'}</td>
                              <td className="py-1 pr-2 font-mono text-slate-300">{s.descent_angle != null ? Number(s.descent_angle).toFixed(1) : '—'}</td>
                              {hasExtra && extraColumnOrder.map((idx) => {
                                const v = extraVal(s, idx)
                                const num = v != null && !Number.isNaN(Number(v)) ? Number(v) : null
                                return (
                                  <td key={idx} className="py-1 pr-2 font-mono text-slate-300">
                                    {num != null ? (Number.isInteger(num) ? num : num.toFixed(2)) : '—'}
                                  </td>
                                )
                              })}
                            </tr>
                          ))}
                          <tr className="border-t-2 border-slate-600 bg-slate-800/50 font-medium text-slate-200">
                            <td className="py-1 pr-2" />
                            <td className="py-1 pr-2 font-mono">{summary.avg_club_speed != null ? summary.avg_club_speed.toFixed(1) : '—'}</td>
                            <td className="py-1 pr-2 font-mono">{summary.avg_ball_speed != null ? summary.avg_ball_speed.toFixed(1) : '—'}</td>
                            <td className="py-1 pr-2 font-mono">{summary.avg_smash != null ? summary.avg_smash.toFixed(2) : '—'}</td>
                            <td className="py-1 pr-2 font-mono">{summary.avg_launch != null ? summary.avg_launch.toFixed(1) : '—'}</td>
                            <td className="py-1 pr-2 font-mono">{summary.avg_spin != null ? Math.round(summary.avg_spin).toLocaleString() : '—'}</td>
                            <td className="py-1 pr-2 font-mono">{summary.avg_carry != null ? Math.round(summary.avg_carry) : '—'}</td>
                            <td className="py-1 pr-2 font-mono">{summary.avg_descent != null ? summary.avg_descent.toFixed(1) : '—'}</td>
                            {hasExtra && summary.avg_extra.map((avgVal, idx) => (
                              <td key={extraColumnOrder[idx]} className="py-1 pr-2 font-mono">
                                {avgVal != null ? (Number.isInteger(avgVal) ? avgVal : avgVal.toFixed(2)) : '—'}
                              </td>
                            ))}
                          </tr>
                        </tbody>
                      </table>
                    </div>
                    {summary.excluded > 0 && (
                      <p className="mt-1 text-xs text-slate-500">{summary.count} included, {summary.excluded} excluded</p>
                    )}
                  </div>
                )
              })()}
            </>
          ) : (
          <div className="flex flex-wrap items-end gap-4">
            <div>
              <label className="block text-xs text-slate-500">Head brand</label>
              <select
                value={initialGamer.head.brand}
                onChange={(e) => setInitialGamer((prev) => ({ ...prev, head: { ...prev.head, brand: e.target.value, model: '' } }))}
                className="mt-0.5 min-w-[140px] rounded border border-slate-700 bg-slate-800 px-2 py-1 text-sm text-slate-200"
              >
                <option value="">— Brand —</option>
                {headBrands.map((b) => (
                  <option key={b} value={b}>{b}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs text-slate-500">Head model</label>
              <select
                value={initialGamer.head.model}
                onChange={(e) => setInitialGamer((prev) => ({ ...prev, head: { ...prev.head, model: e.target.value } }))}
                disabled={!initialGamer.head.brand}
                className="mt-0.5 min-w-[160px] rounded border border-slate-700 bg-slate-800 px-2 py-1 text-sm text-slate-200 disabled:opacity-50"
              >
                <option value="">— Model —</option>
                {headModelsForBrand(initialGamer.head.brand).map((h) => (
                  <option key={h.id ?? h.model} value={h.model}>{h.model}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs text-slate-500">Shaft brand</label>
              <select
                value={initialGamer.shaft.brand}
                onChange={(e) => setInitialGamer((prev) => ({ ...prev, shaft: { brand: e.target.value, flex: '', model: '' } }))}
                className="mt-0.5 min-w-[120px] rounded border border-slate-700 bg-slate-800 px-2 py-1 text-sm text-slate-200"
              >
                <option value="">— Brand —</option>
                {shaftBrands.map((b) => (
                  <option key={b} value={b}>{b}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs text-slate-500">Shaft flex</label>
              <select
                value={initialGamer.shaft.flex}
                onChange={(e) => setInitialGamer((prev) => ({ ...prev, shaft: { ...prev.shaft, flex: e.target.value, model: '' } }))}
                disabled={!initialGamer.shaft.brand}
                className="mt-0.5 min-w-[72px] rounded border border-slate-700 bg-slate-800 px-2 py-1 text-sm text-slate-200 disabled:opacity-50"
              >
                <option value="">— Flex —</option>
                {shaftFlexesForBrand(initialGamer.shaft.brand).map((f) => (
                  <option key={f} value={f}>{f}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs text-slate-500">Shaft model</label>
              <select
                value={initialGamer.shaft.model}
                onChange={(e) => setInitialGamer((prev) => ({ ...prev, shaft: { ...prev.shaft, model: e.target.value } }))}
                disabled={!initialGamer.shaft.brand || !initialGamer.shaft.flex}
                className="mt-0.5 min-w-[140px] rounded border border-slate-700 bg-slate-800 px-2 py-1 text-sm text-slate-200 disabled:opacity-50"
              >
                <option value="">— Model —</option>
                {shaftModelsForBrandFlex(initialGamer.shaft.brand, initialGamer.shaft.flex).map((m) => (
                  <option key={m} value={m}>{m}</option>
                ))}
              </select>
            </div>
          </div>
          )}
        </div>

        {error && (
          <div className="mt-4 rounded-lg border border-red-900/50 bg-red-950/30 px-4 py-3 text-sm text-red-300">
            {error}
          </div>
        )}
        {results.length > 0 && baselineLocked && (() => {
          const baselineHead = (initialGamer?.head && (initialGamer.head.brand || initialGamer.head.model) && heads.length)
            ? heads.find((h) => (h.brand || '').trim() === (initialGamer.head?.brand || '').trim() && (h.model || '').trim() === (initialGamer.head?.model || '').trim()) || null
            : null
          const usedInTestingHeadKeys = new Set(
            results.map((r) => r.roundHead).filter(Boolean).map((h) => headKey(h))
          )
          return (
          <div className="mt-6 space-y-3">
            {results.map((roundData, i) =>
              i === 0 && results.length > 1 ? null : (
            <div key={`wrap-${i}`} className="rounded-lg border border-slate-700 bg-slate-900/30 p-4">
            <Results
              key={`r-${i}-${(roundData.session?.shots?.length ?? 0)}-${roundData.recommendations?.baseline_tag ?? ''}`}
              session={roundData.session}
              recommendations={roundData.recommendations}
              roundHead={roundData.roundHead}
              roundShaft={roundData.roundShaft}
              hideSummaryAndData={i === 0}
              ironHead={roundData.roundHead || baselineHead}
              baselineHead={baselineHead}
              usedInTestingHeadKeys={usedInTestingHeadKeys}
              heads={heads}
              shaftProfiles={shaftProfiles}
              currentRoundNumber={i + 1}
              nextRoundNumber={results.length + 1}
              isLatestRound={i === results.length - 1}
              nextRoundHead={nextRoundHead}
              onBaselineLocked={() => setBaselineLocked(true)}
              onHeadSelectedForNextRound={setNextRoundHead}
              dislikedHeadIds={dislikedHeadIds}
              onHeadDisliked={onHeadDisliked}
              fittingPhase={fittingPhase}
              onFittingPhaseChange={setFittingPhase}
              initialGamer={
                initialGamer.head.brand || initialGamer.head.model || initialGamer.shaft.brand || initialGamer.shaft.flex || initialGamer.shaft.model || initialGamer.clubSpeedMph
                  ? initialGamer
                  : undefined
              }
              className=""
            />
            </div>
            )
            )}
          </div>
          );
        })()}

        {baselineLocked && (
          <>
            <p className="mt-6 mb-2 text-xs font-medium text-slate-400">
              {results.length > 0 ? `Round ${results.length + 1} of testing` : '1st round of testing'}
            </p>
            {nextRoundHead && (
              <div className="mb-4 rounded-lg border border-slate-700/80 bg-slate-800/40 p-3">
                <p className="text-xs font-medium text-slate-400 mb-2">
                  Using for Round {results.length + 1}: <span className="text-slate-200">{[nextRoundHead.brand, nextRoundHead.model].filter(Boolean).join(' ')}</span>
                  <button
                    type="button"
                    onClick={() => { setNextRoundHead(null); setNextRoundShaft({ brand: '', flex: '', model: '' }) }}
                    className="ml-2 text-slate-500 hover:text-slate-300 text-xs"
                  >
                    Clear
                  </button>
                </p>
                <p className="text-xs text-slate-500 mb-1.5">Shaft for Round {results.length + 1} (optional — e.g. if not using TrackMan tags):</p>
                <div className="flex flex-wrap items-end gap-3">
                  <div>
                    <label className="block text-xs text-slate-500">Shaft brand</label>
                    <select
                      value={nextRoundShaft.brand}
                      onChange={(e) => setNextRoundShaft((prev) => ({ ...prev, brand: e.target.value, flex: '', model: '' }))}
                      className="mt-0.5 min-w-[120px] rounded border border-slate-700 bg-slate-800 px-2 py-1 text-sm text-slate-200"
                    >
                      <option value="">— Brand —</option>
                      {shaftBrands.map((b) => (
                        <option key={b} value={b}>{b}</option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="block text-xs text-slate-500">Flex</label>
                    <select
                      value={nextRoundShaft.flex}
                      onChange={(e) => setNextRoundShaft((prev) => ({ ...prev, flex: e.target.value, model: '' }))}
                      disabled={!nextRoundShaft.brand}
                      className="mt-0.5 min-w-[72px] rounded border border-slate-700 bg-slate-800 px-2 py-1 text-sm text-slate-200 disabled:opacity-50"
                    >
                      <option value="">— Flex —</option>
                      {shaftFlexesForBrand(nextRoundShaft.brand).map((f) => (
                        <option key={f} value={f}>{f}</option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="block text-xs text-slate-500">Shaft model</label>
                    <select
                      value={nextRoundShaft.model}
                      onChange={(e) => setNextRoundShaft((prev) => ({ ...prev, model: e.target.value }))}
                      disabled={!nextRoundShaft.brand || !nextRoundShaft.flex}
                      className="mt-0.5 min-w-[140px] rounded border border-slate-700 bg-slate-800 px-2 py-1 text-sm text-slate-200 disabled:opacity-50"
                    >
                      <option value="">— Model —</option>
                      {shaftModelsForBrandFlex(nextRoundShaft.brand, nextRoundShaft.flex).map((m) => (
                        <option key={m} value={m}>{m}</option>
                      ))}
                    </select>
                  </div>
                </div>
              </div>
            )}
            {inputMode === 'upload' && (
              <UploadZone
                onFileSelect={(file) => { setPendingFile(file); setInspectResult(null) }}
                loading={loading}
                accept=".csv,.xlsx,.xls"
                pendingFile={pendingFile}
                onGetRecommendations={handleUpload}
                onInspect={handleInspect}
                inspectLoading={inspectLoading}
                inspectResult={inspectResult}
                baselineColumnIndices={baselineColumnIndices}
                onBaselineColumnIndicesChange={setBaselineColumnIndices}
              />
            )}
            {inputMode === 'manual' && (
              <ManualEntry onSubmit={handleManualSubmit} loading={loading} />
            )}
          </>
        )}
      </main>
    </div>
  )
}

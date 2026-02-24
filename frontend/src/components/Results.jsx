import { useState, useEffect } from 'react'

const API_BASE = import.meta.env.DEV ? '' : ''

export default function Results({ session, recommendations, ironHead, baselineHead: baselineHeadProp, usedInTestingHeadKeys = [], initialGamer, heads = [], shaftProfiles = [], currentRoundNumber = 1, nextRoundNumber = 2, isLatestRound = true, nextRoundHead = null, roundHead = null, roundShaft = null, hideSummaryAndData = false, onBaselineLocked, onHeadSelectedForNextRound, dislikedHeadIds = [], onHeadDisliked, fittingPhase = 'heads', onFittingPhaseChange, extraColumnIndicesFallback = [29, 6, 5, 19, 16, 17, 12, 36, 31], className = '' }) {
  const recs = recommendations?.recommendations ?? []
  const source = recommendations?.session_source ?? session?.source ?? '—'
  const baseline = recommendations?.baseline_tag ?? null
  const [gamerTag, setGamerTag] = useState(null)
  const [manualGamer, setManualGamer] = useState({
    head: { brand: '', model: '' },
    shaft: { brand: '', flex: '', model: '' },
    clubSpeedMph: '',
  })
  const [rankedShafts, setRankedShafts] = useState(null)
  const [rankedShaftsLoading, setRankedShaftsLoading] = useState(false)
  const [manualClubSpeedMph, setManualClubSpeedMph] = useState('')
  const [flexFilter, setFlexFilter] = useState('all')
  const [includeGamer, setIncludeGamer] = useState(true)
  const [shaftLimit, setShaftLimit] = useState(6)
  const [resultsTab, setResultsTab] = useState('head') // 'head' | 'shafts'
  const [showOtherHeadPicker, setShowOtherHeadPicker] = useState(false)
  const [headLikeAnswered, setHeadLikeAnswered] = useState(false) // hide "Did you like it?" after answer
  const [headRecommendation, setHeadRecommendation] = useState(null)
  const [headRecommendationLoading, setHeadRecommendationLoading] = useState(false)
  const [fittingGoal, setFittingGoal] = useState('stoppingPower') // stoppingPower | distance | balanced
  const [headLogic, setHeadLogic] = useState(null)
  const [roundShotsCollapsed, setRoundShotsCollapsed] = useState(false)
  const [excludedRoundShotIndices, setExcludedRoundShotIndices] = useState(() => new Set())

  const isManualGamer = gamerTag === '__manual__'
  const manualShaftLabel = [manualGamer.shaft.brand, manualGamer.shaft.model].filter(Boolean).join(' ') + (manualGamer.shaft.flex ? ` (${manualGamer.shaft.flex})` : '')
  const effectiveGamerTag = isManualGamer ? (manualShaftLabel.trim() || 'Current') : gamerTag

  const shaftLabel = (r) => {
    const p = r.shaft_profile
    if (p?.shaft_name) return p.shaft_name
    if (p?.company) return p.company
    return r.tag ?? '—'
  }

  const baselineRec = baseline != null
    ? recs.find((r) => String(r.tag) === String(baseline) || (r.shaft_profile && r.shaft_profile.shaft_name && String(r.shaft_profile.shaft_name).trim() === String(baseline).trim()))
    : null
  const baselineLabel = baselineRec ? shaftLabel(baselineRec) : baseline
  const baselineFlex = baselineRec?.shaft_profile?.flex

  const recForTag = (tag) => {
    if (tag == null || tag === '') return null
    const t = String(tag).trim()
    return recs.find((r) => String(r.tag) === t || (r.shaft_profile?.shaft_name && String(r.shaft_profile.shaft_name).trim() === t)) ?? null
  }
  const shaftLabelForShot = (shot) => {
    const r = recForTag(shot?.tag)
    if (!r) return shot?.tag ?? '—'
    const label = shaftLabel(r)
    const flex = r.shaft_profile?.flex
    return flex ? `${label} (${flex})` : label
  }

  const parseIndex = (t) => {
    if (t == null || t === '') return null
    const s = String(t).trim()
    const n = Number(s.split(/[,\s]/)[0])
    return Number.isFinite(n) ? n : null
  }

  // When switching to shafts phase, default to Shafts tab
  useEffect(() => {
    if (fittingPhase === 'shafts') setResultsTab('shafts')
  }, [fittingPhase])

  const headKey = (h) => `${(h?.brand ?? '').toString().trim()}|${(h?.model ?? '').toString().trim()}`
  // Category index 0–4: Blade → Game Improvement (mirrors backend category_profiles / alternative)
  const getCategoryIndex = (categoryName) => {
    if (categoryName == null || categoryName === '') return null
    const cat = String(categoryName).trim().toLowerCase()
    if (/game\s*improvement|game\s*impr|^gi$/i.test(cat)) return 4
    if (/speed.*distance|speed\/distance|sgi|super\s*game/i.test(cat)) return 3
    if (/players?\s*distance|player.*dist/i.test(cat)) return 2
    if (/players?\s*control|players?\s*cb|player.*cb/i.test(cat)) return 1
    if (/blade|tour\s*blade|mb\)|^mb$/i.test(cat)) return 0
    return null
  }

  const gamerSummary = !isManualGamer && session?.summaries ? session.summaries.find((s) => {
    const a = parseIndex(s?.tag)
    const b = parseIndex(gamerTag)
    if (a != null && b != null && a === b) return true
    return String(s?.tag ?? '').trim() === String(gamerTag ?? '').trim()
  }) : null
  const clubSpeedFromSession = gamerSummary?.avg_club_speed != null ? Number(gamerSummary.avg_club_speed) : null
  const manualSpeed = (manualGamer.clubSpeedMph !== '' && !Number.isNaN(Number(manualGamer.clubSpeedMph))) ? Number(manualGamer.clubSpeedMph) : null
  const clubSpeedMph = clubSpeedFromSession ?? manualSpeed ?? (manualClubSpeedMph !== '' && !Number.isNaN(Number(manualClubSpeedMph)) ? Number(manualClubSpeedMph) : null)

  // Get value from headLogic row by key (case-insensitive match)
  const headLogicVal = (row, ...keys) => {
    if (!row || typeof row !== 'object') return null
    const key = Object.keys(row).find((k) => keys.some((k2) => (k || '').toLowerCase().includes((k2 || '').toLowerCase())))
    return key != null ? row[key] : null
  }
  // Find headLogic row for a category name or by club speed (first row whose "Club Speed" >= speed)
  const headLogicRowForCategory = (categoryName, speedMph) => {
    if (!Array.isArray(headLogic) || headLogic.length === 0) return null
    const cat = (categoryName || '').trim()
    if (cat) {
      const byCat = headLogic.find((r) => {
        const v = headLogicVal(r, 'Category', 'category')
        return v && String(v).trim().toLowerCase() === cat.toLowerCase()
      })
      if (byCat) return byCat
    }
    if (speedMph != null && Number.isFinite(Number(speedMph))) {
      const speed = Number(speedMph)
      for (let i = 0; i < headLogic.length; i++) {
        const v = headLogicVal(headLogic[i], 'Club Speed', 'Club speed', 'club speed')
        if (v != null && v !== '') {
          const n = Number(String(v).replace(/[^0-9.-]/g, ''))
          if (Number.isFinite(n) && speed <= n) return headLogic[i]
          if (String(v).toLowerCase().includes('+') && Number.isFinite(n) && speed >= n) return headLogic[i]
        }
      }
      return headLogic[headLogic.length - 1] || null
    }
    return headLogic[0] || null
  }

  // Fetch ranked shafts when gamer is set
  useEffect(() => {
    setRankedShafts(null)
    if (!gamerTag) return
    let cancelled = false
    setRankedShaftsLoading(true)
    fetch(`${API_BASE}/api/shafts`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        recommendations: recs,
        gamer_tag: effectiveGamerTag,
        club_speed_mph: clubSpeedMph ?? null,
        flex_filter: flexFilter !== 'all' ? flexFilter : null,
        limit: shaftLimit,
        include_gamer: includeGamer,
        session: session ?? null,
      }),
    })
      .then((res) => res.json().catch(() => ({})))
      .then((data) => {
        if (!cancelled && Array.isArray(data.shafts)) setRankedShafts(data.shafts)
      })
      .finally(() => {
        if (!cancelled) setRankedShaftsLoading(false)
      })
    return () => { cancelled = true }
  }, [gamerTag, clubSpeedMph, flexFilter, shaftLimit, includeGamer, recs, session, effectiveGamerTag])

  // Fetch head recommendation when gamer is set
  useEffect(() => {
    setHeadRecommendation(null)
    if (!gamerTag) return
    let cancelled = false
    setHeadRecommendationLoading(true)
    fetch(`${API_BASE}/api/alternative`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        gamer_tag: effectiveGamerTag,
        recommendations: recs,
        iron_head: ironHead ?? null,
        session: session ?? null,
        fitting_goal: fittingGoal,
        club_speed_mph: clubSpeedMph ?? null,
      }),
    })
      .then((res) => res.json().catch(() => ({})))
      .then((data) => {
        if (!cancelled && data) setHeadRecommendation(data)
      })
      .finally(() => { if (!cancelled) setHeadRecommendationLoading(false) })
    return () => { cancelled = true }
  }, [gamerTag, recs, ironHead, session, fittingGoal, effectiveGamerTag, clubSpeedMph])

  useEffect(() => {
    let cancelled = false
    fetch(`${API_BASE}/api/head-logic`)
      .then((res) => res.json().catch(() => []))
      .then((data) => {
        if (!cancelled && Array.isArray(data)) setHeadLogic(data)
      })
    return () => { cancelled = true }
  }, [])

  // Pre-fill gamer from initialGamer (e.g. entered before session / inspection)
  useEffect(() => {
    if (!initialGamer) return
    const hasHead = initialGamer.head?.brand || initialGamer.head?.model
    const hasShaft = initialGamer.shaft?.brand || initialGamer.shaft?.flex || initialGamer.shaft?.model
    const hasSpeed = initialGamer.clubSpeedMph != null && initialGamer.clubSpeedMph !== ''
    if (!hasHead && !hasShaft && !hasSpeed) return
    setManualGamer({
      head: { brand: (initialGamer.head?.brand || '').trim(), model: (initialGamer.head?.model || '').trim() },
      shaft: {
        brand: (initialGamer.shaft?.brand || '').trim(),
        flex: (initialGamer.shaft?.flex || '').trim(),
        model: (initialGamer.shaft?.model || '').trim(),
      },
      clubSpeedMph: hasSpeed ? String(initialGamer.clubSpeedMph) : '',
    })
    setGamerTag('__manual__')
  }, []) // only on mount when initialGamer provided

  // Baseline goes with the file: default gamer to file's baseline (first tag). On new file upload Results remounts (key in App) so gamerTag is null and we set it here.
  useEffect(() => {
    if (baseline != null && baseline !== '' && gamerTag == null) {
      setGamerTag(baseline)
    }
  }, [baseline, gamerTag])

  // Notify parent when baseline/gamer is set so head selector can be shown
  useEffect(() => {
    if (gamerTag) onBaselineLocked?.()
  }, [gamerTag, onBaselineLocked])

  return (
    <section className={className}>
      <div className="mb-3 flex items-center justify-between">
        <h2 className="text-lg font-semibold text-slate-200">Round {currentRoundNumber} results</h2>
        <span className="rounded-full bg-slate-800 px-3 py-1 text-xs font-medium text-slate-400">
          {source}
        </span>
      </div>

      {/* Head/shaft summary for this round — skip when same as baseline (hideSummaryAndData) */}
      {!hideSummaryAndData && (
      <div className="mb-3 rounded border border-slate-700/80 bg-slate-800/40 px-3 py-2 text-sm text-slate-200">
        <span className="text-slate-500">Head:</span>{' '}
        {roundHead && (roundHead.brand || roundHead.model) ? [roundHead.brand, roundHead.model].filter(Boolean).join(' ') : '—'}
        <span className="mx-2 text-slate-600">·</span>
        <span className="text-slate-500">Shaft:</span>{' '}
        {roundShaft && [roundShaft.brand, roundShaft.flex, roundShaft.model].filter(Boolean).join(' ') || '—'}
      </div>
      )}

      {/* TrackMan shot data for this round — skip when same as baseline to avoid duplicate table */}
      {!hideSummaryAndData && session?.shots?.length > 0 && (() => {
        const shots = session.shots
        const columnLabels = session.column_labels || {}
        const extraColumnOrder = (session.column_order && session.column_order.length > 0) ? session.column_order : extraColumnIndicesFallback
        const excludedSet = excludedRoundShotIndices
        const includedShots = shots.filter((_, i) => !excludedSet.has(i))
        const sum = (key) => includedShots.reduce((a, s) => a + (Number(s[key]) || 0), 0)
        const avg = (key) => (includedShots.length ? sum(key) / includedShots.length : null)
        const extraVal = (shot, idx) => shot.extra_by_index?.[idx] ?? shot.extra_by_index?.[String(idx)]
        const extraLabel = (idx) => columnLabels[idx] ?? columnLabels[String(idx)] ?? `Col ${idx}`
        const hasExtra = (typeof columnLabels === 'object' && columnLabels !== null && Object.keys(columnLabels).length > 0) || (shots[0]?.extra_by_index && Object.keys(shots[0].extra_by_index).length > 0)
        const summary = {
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
        const summaryRow = (
          <tr className="border-t-2 border-slate-600 bg-slate-800/50 font-medium text-slate-200">
            <td className="py-1 pr-2 w-8" />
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
        )
        return (
          <div className="mb-3">
            <div className="flex flex-wrap items-center justify-between gap-2 mb-1">
              <p className="text-xs font-medium text-slate-400">TrackMan data</p>
              <button
                type="button"
                onClick={() => setRoundShotsCollapsed((c) => !c)}
                className="text-xs font-medium text-turf-400 hover:underline"
              >
                {roundShotsCollapsed ? 'Show shot data' : 'Hide shot data'}
              </button>
            </div>
            {/* Summary always visible; when collapsed show only summary row in a compact table */}
            <div className={`overflow-x-auto rounded border border-slate-700/80 ${!roundShotsCollapsed ? 'max-h-[35vh] overflow-y-auto' : ''}`}>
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
                  {!roundShotsCollapsed && shots.map((s, i) => (
                    <tr
                      key={i}
                      className={`border-b border-slate-800/80 ${excludedSet.has(i) ? 'bg-slate-800/60 opacity-60' : ''}`}
                    >
                      <td className="py-1 pr-2 w-8">
                        <label className="flex cursor-pointer items-center justify-center">
                          <input
                            type="checkbox"
                            checked={excludedSet.has(i)}
                            onChange={() => {
                              setExcludedRoundShotIndices((prev) => {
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
                  {summaryRow}
                </tbody>
              </table>
            </div>
            {roundShotsCollapsed && (
              <p className="mt-1 text-xs text-slate-500">
                {includedShots.length} included{excludedSet.size > 0 ? `, ${excludedSet.size} excluded` : ''}
              </p>
            )}
          </div>
        )
      })()}

      {isLatestRound && (
      <>
      <div className="mb-4 flex flex-wrap items-center gap-3 border-b border-slate-800 pb-3">
        <button
          type="button"
          onClick={() => setResultsTab('head')}
          className={`rounded-lg px-3 py-1.5 text-sm font-medium ${resultsTab === 'head' ? 'bg-turf-600 text-white' : 'bg-slate-800 text-slate-400 hover:text-slate-200'}`}
        >
          Head recommendations
        </button>
        <button
          type="button"
          onClick={() => setResultsTab('shafts')}
          className={`rounded-lg px-3 py-1.5 text-sm font-medium ${resultsTab === 'shafts' ? 'bg-turf-600 text-white' : 'bg-slate-800 text-slate-400 hover:text-slate-200'}`}
        >
          Shafts
        </button>
        {ironHead && (ironHead.brand || ironHead.model) && (
          <span className="text-xs text-turf-400">
            Head locked — now choose shafts →
          </span>
        )}
        {isLatestRound && fittingPhase === 'heads' && onFittingPhaseChange && (
          <button
            type="button"
            onClick={() => onFittingPhaseChange('shafts')}
            className="rounded-lg border border-turf-600/60 bg-turf-950/30 px-3 py-1.5 text-sm font-medium text-turf-300 hover:bg-turf-900/40"
          >
            Done with head testing → go to shafts
          </button>
        )}
        {isLatestRound && fittingPhase === 'shafts' && (
          <button
            type="button"
            onClick={() => { setResultsTab('head'); setShowOtherHeadPicker(true) }}
            className="rounded-lg border border-slate-600 bg-slate-800 px-3 py-1.5 text-sm font-medium text-slate-300 hover:bg-slate-700"
          >
            Try another head
          </button>
        )}
      </div>

      {resultsTab === 'head' && (
        <div className="mb-8">
          {!gamerTag ? (
            <div className="rounded-lg border border-slate-800 bg-slate-900/50 p-4">
              <p className="text-slate-500">
                Set your gamer (baseline) in the <strong className="text-slate-400">Gamer / Baseline</strong> section at the top of the page to see head options by category.
              </p>
            </div>
          ) : (() => {
            // Center category is always the baseline/gamer head so it never changes between rounds
            const categoryGamerHead = baselineHeadProp && (baselineHeadProp.brand || baselineHeadProp.model)
              ? baselineHeadProp
              : (initialGamer?.head && (initialGamer.head.brand || initialGamer.head.model) && heads.length > 0
                ? heads.find((h) => (h.brand || '').trim() === (initialGamer.head.brand || '').trim() && (h.model || '').trim() === (initialGamer.head.model || '').trim()) || null
                : null)
            const gamerHead = categoryGamerHead
            const currentIndex = gamerHead && gamerHead.categoryName != null
              ? (getCategoryIndex(gamerHead.categoryName) ?? 2)
              : 2
            const idxLeft = Math.max(0, currentIndex - 1)
            const idxMid = currentIndex
            const idxRight = Math.min(4, currentIndex + 1)
            const byCategory = (idx) => heads.filter((h) => getCategoryIndex(h.categoryName) === idx)
            // For recommendations, only show heads marked active (so we don't recommend PXG etc. that you don't carry)
            const isActive = (h) => {
              const a = h.active
              if (a === false || a === 'false') return false
              if (a === true || a === 'true') return true
              return true // missing/undefined/other → treat as active for backward compat
            }
            const activeHeads = heads.filter(isActive)
            const dislikedSet = dislikedHeadIds instanceof Set ? dislikedHeadIds : new Set(dislikedHeadIds || [])
            const usedSet = usedInTestingHeadKeys instanceof Set ? usedInTestingHeadKeys : new Set(usedInTestingHeadKeys || [])
            // Heads already used in a round are excluded from the three panels (only in "Other head" dropdown), except the baseline/gamer
            const recommendedHeads = activeHeads.filter((h) => {
              if (dislikedSet.has(headKey(h))) return false
              if (usedSet.has(headKey(h)) && (!gamerHead || headKey(h) !== headKey(gamerHead))) return false
              return true
            })
            const allHeadsForOther = activeHeads.filter((h) => !dislikedSet.has(headKey(h)))
            const byCategoryActive = (idx) => recommendedHeads.filter((h) => getCategoryIndex(h.categoryName) === idx)
            // Category display names (match backend order: 0 Blade → 4 Game Improvement)
            const categoryNameForIndex = (idx) => {
              const names = ['Blade', 'Players Control', 'Players Distance', 'Speed / Distance', 'Game Improvement']
              return names[idx] ?? `Category ${idx}`
            }
            // Pick one head per brand in this category (up to 8), so each panel shows different brands
            const pickOnePerBrand = (list, limit = 8) => {
              const byBrand = {}
              list.forEach((h) => {
                const b = (h.brand || '').trim() || 'Other'
                if (!byBrand[b]) byBrand[b] = h // keep first head we see per brand
              })
              return Object.values(byBrand).slice(0, limit)
            }
            const leftHeads = pickOnePerBrand(byCategoryActive(idxLeft), 8)
            const midHeads = pickOnePerBrand(byCategoryActive(idxMid), 8)
            const rightHeads = pickOnePerBrand(byCategoryActive(idxRight), 8)
            // Put gamer head first in each panel if it's in that panel's list
            const orderWithGamerFirst = (list, gamer) => {
              if (!gamer || list.length === 0) return list
              const k = headKey(gamer)
              const idx = list.findIndex((h) => headKey(h) === k)
              if (idx <= 0) return list
              const rest = list.filter((h) => headKey(h) !== k)
              return [list[idx], ...rest]
            }
            const isGamerHead = (h) => gamerHead && headKey(h) === headKey(gamerHead)
            const isChosenHead = (h) => nextRoundHead && headKey(h) === headKey(nextRoundHead)
            const headButtonLabel = (h) => {
              if (isChosenHead(h)) return 'Chosen for next round'
              if (isGamerHead(h)) return 'Use the current head again'
              return `Use for Round ${nextRoundNumber}`
            }
            const headButtonClass = (h) => {
              if (isChosenHead(h)) return 'mt-2 rounded bg-turf-600 px-2 py-1 text-xs font-medium text-white ring-2 ring-turf-400 ring-offset-1 ring-offset-slate-800'
              if (nextRoundHead) return 'mt-2 rounded bg-slate-600 px-2 py-1 text-xs font-medium text-slate-400 cursor-pointer hover:bg-slate-500 hover:text-slate-300'
              return 'mt-2 rounded bg-turf-600 px-2 py-1 text-xs font-medium text-white hover:bg-turf-500'
            }
            const leftOrdered = orderWithGamerFirst(leftHeads, gamerHead)
            const midOrdered = orderWithGamerFirst(midHeads, gamerHead)
            const rightOrdered = orderWithGamerFirst(rightHeads, gamerHead)
            return (
              <>
                {ironHead && (ironHead.brand || ironHead.model) && !headLikeAnswered && onHeadDisliked && isLatestRound && (
                  <div className="mb-4 rounded-lg border border-slate-700 bg-slate-800/60 p-3">
                    <p className="text-xs font-medium text-slate-400 mb-2">Did you like the {[ironHead.brand, ironHead.model].filter(Boolean).join(' ')}?</p>
                    <div className="flex flex-wrap gap-2">
                      <button type="button" onClick={() => setHeadLikeAnswered(true)} className="rounded bg-emerald-700/60 px-3 py-1 text-xs font-medium text-emerald-200 hover:bg-emerald-600/60">Yes</button>
                      <button type="button" onClick={() => { setHeadLikeAnswered(true); onHeadDisliked(ironHead) }} className="rounded bg-red-900/50 px-3 py-1 text-xs font-medium text-red-200 hover:bg-red-800/50">No</button>
                      <button type="button" onClick={() => setHeadLikeAnswered(true)} className="rounded bg-slate-600 px-3 py-1 text-xs font-medium text-slate-300 hover:bg-slate-500">Undecided</button>
                    </div>
                  </div>
                )}
              <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
                <div className="rounded-lg border border-slate-800 bg-slate-900/50 p-4">
                  <h3 className="text-sm font-medium text-slate-400">{categoryNameForIndex(idxLeft)}</h3>
                  <p className="mt-1 text-xs text-slate-500">One category more control</p>
                  <ul className="mt-3 space-y-2">
                    {leftOrdered.length === 0 ? (
                      <li className="text-xs text-slate-500">No heads in this category</li>
                    ) : (
                      leftOrdered.map((h) => (
                        <li key={h.id ?? `${h.brand}-${h.model}`} className="rounded border border-slate-700/80 bg-slate-800/40 p-2">
                          <p className="text-sm font-medium text-slate-200">{h.brand} {h.model}</p>
                          {h.categoryName && <p className="text-xs text-slate-500">{h.categoryName}</p>}
                          {isLatestRound && onHeadSelectedForNextRound && (
                            <button
                              type="button"
                              onClick={() => onHeadSelectedForNextRound(h)}
                              className={headButtonClass(h)}
                            >
                              {headButtonLabel(h)}
                            </button>
                          )}
                        </li>
                      ))
                    )}
                  </ul>
                </div>
                <div className="rounded-lg border-2 border-turf-600/50 bg-turf-950/20 p-4">
                  <h3 className="text-sm font-medium text-turf-400">{categoryNameForIndex(idxMid)}</h3>
                  <p className="mt-1 text-xs text-slate-500">Your current category</p>
                  <ul className="mt-3 space-y-2">
                    {midOrdered.length === 0 ? (
                      <li className="text-xs text-slate-500">No heads in this category</li>
                    ) : (
                      midOrdered.map((h) => (
                        <li key={h.id ?? `${h.brand}-${h.model}`} className="rounded border border-slate-700/80 bg-slate-800/40 p-2">
                          <p className="text-sm font-medium text-slate-200">{h.brand} {h.model}</p>
                          {h.categoryName && <p className="text-xs text-slate-500">{h.categoryName}</p>}
                          {isLatestRound && onHeadSelectedForNextRound && (
                            <button
                              type="button"
                              onClick={() => onHeadSelectedForNextRound(h)}
                              className={headButtonClass(h)}
                            >
                              {headButtonLabel(h)}
                            </button>
                          )}
                        </li>
                      ))
                    )}
                  </ul>
                </div>
                <div className="rounded-lg border border-slate-800 bg-slate-900/50 p-4">
                  <h3 className="text-sm font-medium text-slate-400">{categoryNameForIndex(idxRight)}</h3>
                  <p className="mt-1 text-xs text-slate-500">One category more forgiveness</p>
                  <ul className="mt-3 space-y-2">
                    {rightOrdered.length === 0 ? (
                      <li className="text-xs text-slate-500">No heads in this category</li>
                    ) : (
                      rightOrdered.map((h) => (
                        <li key={h.id ?? `${h.brand}-${h.model}`} className="rounded border border-slate-700/80 bg-slate-800/40 p-2">
                          <p className="text-sm font-medium text-slate-200">{h.brand} {h.model}</p>
                          {h.categoryName && <p className="text-xs text-slate-500">{h.categoryName}</p>}
                          {isLatestRound && onHeadSelectedForNextRound && (
                            <button
                              type="button"
                              onClick={() => onHeadSelectedForNextRound(h)}
                              className={headButtonClass(h)}
                            >
                              {headButtonLabel(h)}
                            </button>
                          )}
                        </li>
                      ))
                    )}
                  </ul>
                </div>
              </div>

              {isLatestRound && (
              <div className="mt-6 border-t border-slate-700/80 pt-4">
                {!showOtherHeadPicker ? (
                  onHeadSelectedForNextRound && (
                    <button
                      type="button"
                      onClick={() => setShowOtherHeadPicker(true)}
                      className="rounded border border-slate-600 bg-slate-800 px-3 py-2 text-sm font-medium text-slate-300 hover:bg-slate-700"
                    >
                      Other head
                    </button>
                  )
                ) : (
                  <div className="rounded border border-slate-700 bg-slate-800/60 p-3">
                    <p className="text-xs font-medium text-slate-400 mb-2">Choose an active head not listed above:</p>
                    <select
                      className="mb-2 w-full max-w-xs rounded border border-slate-600 bg-slate-800 px-2 py-1.5 text-sm text-slate-200"
                      defaultValue=""
                      onChange={(e) => {
                        const val = e.target.value
                        if (!val) return
                        const h = allHeadsForOther.find((x) => headKey(x) === val)
                        if (h && onHeadSelectedForNextRound) { onHeadSelectedForNextRound(h); setShowOtherHeadPicker(false) }
                      }}
                    >
                      <option value="">— Select head —</option>
                      {allHeadsForOther.map((h) => (
                        <option key={headKey(h)} value={headKey(h)}>{h.brand} {h.model}{h.categoryName ? ` (${h.categoryName})` : ''}</option>
                      ))}
                    </select>
                    <button type="button" onClick={() => setShowOtherHeadPicker(false)} className="ml-2 text-xs text-slate-500 hover:text-slate-300">Cancel</button>
                  </div>
                )}
              </div>
              )}
              </>
            )
          })()}
        </div>
      )}

      {resultsTab === 'shafts' && (
      <>
      <div className="space-y-3">
        <h3 className="text-sm font-medium text-slate-400">Ranked shafts (from your session)</h3>
        <p className="text-xs text-slate-500">
          Shafts below ranked by efficiency, consistency, and hold greens. Set a gamer to see alternative shafts.
        </p>
        {recs.some((r) => !r.shaft_profile) && (
          <p className="rounded border border-slate-700/80 bg-slate-800/40 px-3 py-2 text-xs text-slate-400">
            Shaft names from your Active Shafts sheet (active Iron only). Ensure the backend CSV URL is set.
          </p>
        )}
        {recs.length === 0 ? (
          <p className="text-slate-500">No recommendations to show.</p>
        ) : (
          <ul className="space-y-3">
            {recs.map((r) => {
              const shaftName = shaftLabel(r)
              const flex = r.shaft_profile?.flex
              const shaftDisplay = flex ? `${shaftName} (${flex})` : shaftName
              const isGamer = !isManualGamer && gamerTag != null && String(r.tag) === String(gamerTag)
              return (
                <li
                  key={r.tag}
                  className={`rounded-lg border bg-slate-900/50 p-4 ${isGamer ? 'border-turf-500/60 ring-1 ring-turf-500/30' : 'border-slate-800'}`}
                >
                  <div className="flex items-start justify-between gap-4">
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-mono text-sm font-medium text-turf-400">#{r.rank}</span>
                        <span className="text-sm text-slate-300">{shaftDisplay}</span>
                        <span className="text-slate-500">[{r.tag}]</span>
                        {isGamer && (
                          <span className="rounded bg-turf-600/80 px-2 py-0.5 text-xs font-medium text-white">
                            Gamer
                          </span>
                        )}
                      </div>
                      <p className="mt-1 text-sm text-slate-300">{r.explanation}</p>
                      {r.vs_baseline && (
                        <p className="mt-1 text-xs text-slate-500">{r.vs_baseline}</p>
                      )}
                      <button
                        type="button"
                        onClick={() => {
                          if (isGamer) { setGamerTag(null) } else { setGamerTag(r.tag); setManualGamer({ head: { brand: '', model: '' }, shaft: { brand: '', flex: '', model: '' }, clubSpeedMph: '' }) }
                        }}
                        className="mt-2 text-xs font-medium text-turf-400 hover:text-turf-300 hover:underline"
                      >
                        {isGamer ? 'Clear gamer' : 'Set as gamer'}
                      </button>
                      {r.shaft_profile && (
                        <div className="mt-3 rounded border border-slate-700/80 bg-slate-800/50 px-3 py-2">
                          <div className="flex flex-wrap gap-x-4 gap-y-0.5 text-xs text-slate-500">
                            {r.shaft_profile.company && <span>{r.shaft_profile.company}</span>}
                            {r.shaft_profile.weight != null && <span>{r.shaft_profile.weight}g</span>}
                            {r.shaft_profile.flex && <span>Flex {r.shaft_profile.flex}</span>}
                            {r.shaft_profile.butt_cpm != null && r.shaft_profile.butt_cpm > 0 && (
                              <span>CPM {r.shaft_profile.butt_cpm}</span>
                            )}
                          </div>
                        </div>
                      )}
                    </div>
                    <div className="shrink-0 rounded bg-slate-800 px-2 py-1 font-mono text-xs text-slate-400">
                      {(r.confidence * 100).toFixed(0)}%
                    </div>
                  </div>
                </li>
              )
            })}
          </ul>
        )}
      </div>

      {gamerTag && (
        <div className="mt-6 rounded-lg border border-turf-800/50 bg-turf-950/20 p-4">
          <h3 className="text-sm font-medium text-turf-400">Alternative shafts to try</h3>
          <p className="mt-1 text-xs text-slate-400">
            Ranked by similarity to your gamer [<span className="font-mono text-slate-300">{effectiveGamerTag}</span>]
            — 2 close (±10g), 2 lighter, 2 heavier.
          </p>
          {!clubSpeedFromSession && !isManualGamer && (
            <div className="mt-3">
              <label className="block text-xs font-medium text-slate-500">6i club speed (mph)</label>
              <input
                type="text"
                inputMode="decimal"
                value={manualClubSpeedMph}
                onChange={(e) => setManualClubSpeedMph(e.target.value)}
                placeholder="e.g. 92"
                className="mt-1 w-24 rounded border border-slate-700 bg-slate-800 px-2 py-1.5 text-sm text-slate-200 placeholder-slate-500"
              />
            </div>
          )}
          <div className="mt-3 flex flex-wrap items-center gap-4">
            <div>
              <label className="block text-xs font-medium text-slate-500">Flex filter</label>
              <select
                value={flexFilter}
                onChange={(e) => setFlexFilter(e.target.value)}
                className="mt-1 rounded border border-slate-700 bg-slate-800 px-2 py-1.5 text-sm text-slate-200"
              >
                <option value="all">All flexes</option>
                <option value="R">R only</option>
                <option value="S">S only</option>
                <option value="X">X only</option>
                <option value="R,S">R and S</option>
                <option value="S,X">S and X</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-500">Max shafts</label>
              <select
                value={shaftLimit}
                onChange={(e) => setShaftLimit(Number(e.target.value))}
                className="mt-1 rounded border border-slate-700 bg-slate-800 px-2 py-1.5 text-sm text-slate-200"
              >
                <option value={6}>6</option>
                <option value={10}>10</option>
                <option value={12}>12</option>
                <option value={20}>20</option>
              </select>
            </div>
            <label className="flex cursor-pointer items-center gap-2 pt-5">
              <input
                type="checkbox"
                checked={includeGamer}
                onChange={(e) => setIncludeGamer(e.target.checked)}
                className="rounded border-slate-600 bg-slate-800 text-turf-500 focus:ring-turf-500"
              />
              <span className="text-xs text-slate-400">Include gamer in list</span>
            </label>
          </div>
          {rankedShafts && rankedShafts.length > 0 && (
            <div className="mt-3 flex justify-end">
              <button
                type="button"
                onClick={() => {
                  const blob = new Blob([JSON.stringify({ session, recommendations, rankedShafts: rankedShafts }, null, 2)], { type: 'application/json' })
                  const a = document.createElement('a')
                  a.href = URL.createObjectURL(blob)
                  a.download = `shaft-fitting-${new Date().toISOString().slice(0, 10)}.json`
                  a.click()
                  URL.revokeObjectURL(a.href)
                }}
                className="rounded border border-slate-600 bg-slate-800 px-3 py-1.5 text-xs font-medium text-slate-300 hover:bg-slate-700"
              >
                Export JSON
              </button>
            </div>
          )}
          {rankedShaftsLoading ? (
            <p className="mt-3 text-sm text-slate-500">Loading shafts…</p>
          ) : rankedShafts && rankedShafts.length > 0 ? (
            <ul className="mt-3 space-y-3">
              {rankedShafts.map((s, i) => {
                const isGamer = s.profile_tendency === 'gamer'
                return (
                  <li
                    key={s.index ?? i}
                    className={`rounded border p-3 ${isGamer ? 'border-turf-600/50 bg-turf-950/20' : 'border-slate-700/80 bg-slate-900/40'}`}
                  >
                    <div className="flex flex-wrap items-center gap-2 text-sm">
                      <span className="font-mono text-slate-500">#{i + 1}</span>
                      {s.profile_tendency_label && (
                        <span
                          className={`rounded px-1.5 py-0.5 text-xs font-medium ${
                            isGamer ? 'bg-turf-700/60 text-turf-200' : 'bg-slate-700/80 text-slate-300'
                          }`}
                        >
                          {s.profile_tendency_label}
                        </span>
                      )}
                      <span className="text-slate-300">{s.shaft_name ?? '—'}</span>
                      {((s.weight != null && Number(s.weight) > 0) || s.flex) && (
                        <span className="text-xs text-slate-500">
                          {[s.weight != null && Number(s.weight) > 0 ? `${s.weight}g` : null, s.flex]
                            .filter(Boolean)
                            .join(' · ')}
                        </span>
                      )}
                      {s.launch_spin_tendency && (
                        <span className="rounded bg-slate-700/50 px-1.5 py-0.5 text-xs text-slate-400">
                          {s.launch_spin_tendency}
                        </span>
                      )}
                      {s.fit_score != null && (
                        <span className="rounded bg-turf-700/40 px-1.5 py-0.5 text-xs font-medium text-turf-200">
                          Fit: {s.fit_score}
                        </span>
                      )}
                    </div>
                    {s.blurb && <p className="mt-2 text-xs leading-relaxed text-slate-400">{s.blurb}</p>}
                    {s.fit_score_breakdown && (
                      <p className="mt-2 text-xs text-slate-500">
                        Why: speed {s.fit_score_breakdown.speed_fit_penalty} · weight {s.fit_score_breakdown.weight_penalty} · CPM {s.fit_score_breakdown.cpm_penalty} · flex {s.fit_score_breakdown.flex_penalty}
                        {s.fit_score_breakdown.launch_spin_penalty != null && s.fit_score_breakdown.launch_spin_penalty > 0 ? ` · launch/spin ${s.fit_score_breakdown.launch_spin_penalty}` : ''}
                        {' '}→ total penalty {s.fit_score_breakdown.total_penalty}
                      </p>
                    )}
                  </li>
                )
              })}
            </ul>
          ) : rankedShafts && rankedShafts.length === 0 ? (
            <p className="mt-3 text-sm text-slate-500">
              No shaft profiles loaded. Check Active Shafts CSV URL and that the sheet has active Iron rows.
            </p>
          ) : null}
        </div>
      )}
      </>
      )}
      </>
      )}
    </section>
  )
}

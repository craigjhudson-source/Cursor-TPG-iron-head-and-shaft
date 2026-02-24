// Works with the Option 1 dataset (ironHeadMatrix)
import ironHeadMatrix from '../data/ironHeadMatrix.js'

/**
 * Speed bands for 6i club speed (mph)
 */
export function getSpeedBand6i(clubSpeedMph) {
  if (clubSpeedMph < 83) return 'low'     // 75–82
  if (clubSpeedMph < 93) return 'mid'     // 83–92
  return 'high'                            // 93+
}

/**
 * AoA buckets (degrees)
 */
export function getAoABucket(aoaDeg) {
  if (aoaDeg <= -5) return 'steep'
  if (aoaDeg >= -1) return 'shallow'
  return 'neutral'
}

/**
 * Ideal targets by speed band (6i) — baseline = stopping power / holding greens.
 * Aligned with your optimal table: 80/85/90/95 mph → launch, spin, peak, descent.
 */
export const idealTargets6i = {
  low:  { launchMin: 17, launchMax: 19, spinMin: 6500, spinMax: 7400, descentMin: 45, peakMin: 85 },   // ~80 mph
  mid:  { launchMin: 15, launchMax: 17, spinMin: 5800, spinMax: 6500, descentMin: 47, peakMin: 95 },   // ~85–90 mph
  high: { launchMin: 14, launchMax: 16, spinMin: 5500, spinMax: 6200, descentMin: 48, peakMin: 100 },  // ~95 mph
}

/** Fitting goal: stoppingPower = baseline; distance / balanced = derived from baseline */
export const FITTING_GOALS = {
  stoppingPower: 'stoppingPower',
  distance: 'distance',
  balanced: 'balanced',
}

/** Offsets applied to baseline (idealTargets6i) when fitting goal is not stopping power */
const GOAL_OFFSETS = {
  distance: {
    spinDelta: -750,      // ~700–800 rpm less for optimize distance
    launchDelta: -0.75,
    descentDelta: -2.5,
    peakDelta: -4,
  },
  balanced: {
    spinDelta: -375,
    launchDelta: -0.4,
    descentDelta: -1.2,
    peakDelta: -2,
  },
}

/**
 * Return ideal targets for the given speed band and fitting goal.
 * stoppingPower = baseline; distance / balanced = derived from baseline.
 */
export function getIdealForGoal(speedBand, fittingGoal = FITTING_GOALS.stoppingPower) {
  const base = idealTargets6i[speedBand]
  if (!base) return base
  if (fittingGoal === FITTING_GOALS.stoppingPower) return base
  const offsets = GOAL_OFFSETS[fittingGoal]
  if (!offsets) return base
  return {
    launchMin: base.launchMin + offsets.launchDelta,
    launchMax: base.launchMax + offsets.launchDelta,
    spinMin: Math.max(0, base.spinMin + offsets.spinDelta),
    spinMax: Math.max(0, base.spinMax + offsets.spinDelta),
    descentMin: base.descentMin + offsets.descentDelta,
    peakMin: Math.max(0, base.peakMin + offsets.peakDelta),
  }
}

function midpoint(min, max) {
  return (min + max) / 2
}

function clamp(n, min, max) {
  return Math.max(min, Math.min(max, n))
}

/**
 * Optional: simple estimators for peak/descent if you don't have them.
 * If you DO have measured peak/descent, pass them in and we won't estimate.
 * Typical 6i peak heights: ~80–105 ft for amateurs, ~90–110 ft for faster players.
 */
function estimatePeakFt({ clubSpeed, launchDeg }) {
  // Peak scales with speed and launch; tuned to give ~85–110 ft for typical 6i
  return 35 + clubSpeed * 0.6 + launchDeg * 1.2
}

function estimateDescentDeg({ clubSpeed, launchDeg, spinRpm }) {
  // rough: higher spin and launch -> steeper descent
  return 38 + (launchDeg * 0.45) + (spinRpm / 10000) * 6 + (clubSpeed - 85) * 0.05 // tune later
}

/**
 * Compute predicted changes from head only using speed band + AoA multiplier
 */
function predictWithHead(player, head) {
  const speedBand = getSpeedBand6i(player.clubSpeed)
  const aoaBucket = getAoABucket(player.aoa)

  const spinEffect =
    head.spinAdjust[speedBand] * head.aoaMultiplier[aoaBucket]

  // Launch effect usually less AoA-sensitive; keep stable.
  const launchEffect = head.launchDelta[speedBand]

  const predictedSpin = player.spin + spinEffect
  const predictedLaunch = player.launch + launchEffect

  const predictedBallSpeed =
    (typeof player.ballSpeed === 'number')
      ? player.ballSpeed + head.ballSpeedDelta
      : undefined

  const predictedPeak =
    (typeof player.peak === 'number')
      ? player.peak
      : estimatePeakFt({ clubSpeed: player.clubSpeed, launchDeg: predictedLaunch })

  const predictedDescent =
    (typeof player.descent === 'number')
      ? player.descent
      : estimateDescentDeg({ clubSpeed: player.clubSpeed, launchDeg: predictedLaunch, spinRpm: predictedSpin })

  // Estimate dynamic loft from launch and AoA (Launch ≈ 0.85 * Dynamic Loft + 0.15 * AoA)
  const predictedDynamicLoft = Math.round(((predictedLaunch - 0.15 * player.aoa) / 0.85) * 10) / 10
  const predictedSpinLoft = Math.round((predictedDynamicLoft - player.aoa) * 10) / 10

  return {
    speedBand,
    aoaBucket,
    predictedSpin,
    predictedLaunch,
    predictedBallSpeed,
    predictedPeak,
    predictedDescent,
    predictedDynamicLoft,
    predictedSpinLoft,
  }
}

/**
 * Score how close a prediction is to ideal window.
 * Lower score = better.
 */
function scorePrediction(pred, ideal) {
  const targetLaunch = midpoint(ideal.launchMin, ideal.launchMax)
  const targetSpin   = midpoint(ideal.spinMin, ideal.spinMax)

  // Normalise weights (tune these later)
  const wLaunch = 1.0
  const wSpin   = 1.0
  const wSafety = 2.0

  const launchErr = Math.abs(pred.predictedLaunch - targetLaunch)
  const spinErr   = Math.abs(pred.predictedSpin - targetSpin) / 250 // 250 rpm ~= 1 "unit"

  // Safety penalties if predicted floors are not met (using ideal mins here)
  const peakPenalty    = pred.predictedPeak < ideal.peakMin ? (ideal.peakMin - pred.predictedPeak) / 5 : 0
  const descentPenalty = pred.predictedDescent < ideal.descentMin ? (ideal.descentMin - pred.predictedDescent) * 1.5 : 0

  return (wLaunch * launchErr) + (wSpin * spinErr) + (wSafety * (peakPenalty + descentPenalty))
}

/**
 * Recommend top N heads given player data.
 *
 * player = {
 *   clubSpeed: number,   // mph (6i club speed)
 *   launch: number,      // degrees
 *   spin: number,        // rpm
 *   aoa: number,         // degrees (negative = down)
 *   // optional:
 *   ballSpeed?: number,
 *   peak?: number,       // ft
 *   descent?: number     // degrees
 * }
 *
 * options = {
 *   topN?: number,
 *   brand?: string,              // e.g. "Titleist"
 *   allowedCategories?: number[], // e.g. [1,2,3]
 *   fittingGoal?: 'stoppingPower' | 'distance' | 'balanced'
 * }
 */
export function recommendIronHeads(player, options = {}) {
  const topN = options.topN ?? 3
  const fittingGoal = options.fittingGoal ?? FITTING_GOALS.stoppingPower

  const speedBand = getSpeedBand6i(player.clubSpeed)
  const ideal = getIdealForGoal(speedBand, fittingGoal)

  let candidates = ironHeadMatrix

  if (options.brand) {
    const b = options.brand.toLowerCase()
    candidates = candidates.filter(h => h.brand.toLowerCase() === b)
  }
  if (Array.isArray(options.allowedCategories) && options.allowedCategories.length) {
    const allowed = new Set(options.allowedCategories)
    candidates = candidates.filter(h => allowed.has(h.category))
  }

  // Predict + score + safeguard (using head-level floors too)
  const ranked = candidates.map(head => {
    const pred = predictWithHead(player, head)

    // Hard blocks: head-specific floors (keeps you from recommending "can't hold greens")
    const hardBlock =
      pred.predictedDescent < head.descentFloor ||
      pred.predictedPeak < head.peakFloor

    const baseScore = scorePrediction(pred, ideal)
    const finalScore = hardBlock ? baseScore + 999 : baseScore

    return {
      head,
      prediction: pred,
      score: finalScore,
      hardBlock,
      speedBand: pred.speedBand,
      aoaBucket: pred.aoaBucket,
    }
  })

  ranked.sort((a, b) => a.score - b.score)

  return ranked.slice(0, topN).map(r => ({
    category: r.head.category,
    categoryName: r.head.categoryName,
    brand: r.head.brand,
    model: r.head.model,
    loft6i: r.head.loft6i,
    forgivenessScore: r.head.forgivenessScore,
    hardBlock: r.hardBlock,
    score: Number(r.score.toFixed(2)),
    predicted: {
      launch: Number(r.prediction.predictedLaunch.toFixed(2)),
      spin: Math.round(r.prediction.predictedSpin),
      peak: Number(r.prediction.predictedPeak.toFixed(1)),
      descent: Number(r.prediction.predictedDescent.toFixed(1)),
      dynamicLoft: r.prediction.predictedDynamicLoft,
      spinLoft: r.prediction.predictedSpinLoft,
      ballSpeed: typeof r.prediction.predictedBallSpeed === 'number'
        ? Number(r.prediction.predictedBallSpeed.toFixed(2))
        : undefined,
    },
    meta: {
      speedBand: r.speedBand,
      aoaBucket: r.aoaBucket,
    },
  }))
}

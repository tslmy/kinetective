// Turning a simulation result into words, without a DOM, so it can be tested in Node.

import { scoreText } from './progress.js'

/**
 * The species of a result, worst match first. Species without a match (their
 * true curve is zero) go last, in their original order.
 * Returns [{ name, index, match }] where match is a percentage or null.
 */
export function speciesByMatch (result) {
  const scores = result.species_scores || []
  return result.species
    .map((name, index) => ({ name, index, match: scores[index] ?? null }))
    .sort((a, b) => (a.match ?? Infinity) - (b.match ?? Infinity))
}

/** How far apart two curves must be to count as wrong, as a part of the true curve's highest point. */
const APART = 0.05

/** The first point where species `i` goes wrong, or Infinity. */
function firstGap ({ true: truth, user }, i) {
  const apart = APART * Math.max(...truth[i])
  const at = truth[i].findIndex((amount, t) => Math.abs(amount - user[i][t]) > apart)
  return at < 0 ? Infinity : at
}

/**
 * One line on where the player's curves differ, or null if nothing to say: the
 * species that goes wrong first in time, then the worst of the others. Late
 * products often match worst, but only because of a mistake upstream.
 */
export function summarizeMatches (result) {
  if (!result.user || !result.species_scores) return null
  const off = speciesByMatch(result).filter((s) => s.match !== null && s.match < 95)
  if (off.length === 0) return 'Every species follows the true curve closely.'
  const first = off.reduce((a, b) => (firstGap(result, b.index) < firstGap(result, a.index) ? b : a))
  const named = (s) => `${s.name} (${Math.round(s.match)}% match)`
  const others = off.filter((s) => s !== first).slice(0, 2)
  return `First to go wrong: ${named(first)}. Look for a missing or wrong step that makes or uses it.` +
    (others.length ? ` Furthest off after that: ${others.map(named).join(', ')}.` : '')
}

/** The index of the run with the lowest score, or 0 if the result has no runs. */
export function worstRun (result) {
  const runs = result.runs || []
  return runs.reduce((worst, run, i) => (run.score < runs[worst].score ? i : worst), 0)
}

/**
 * The result with run `index`'s curves and species matches at the top level,
 * where the charts and the summary read them. The score stays the overall one.
 */
export function showRun (result, index) {
  const { time, time_unit: timeUnit, true: truth, user, species_scores: matches } = result.runs[index]
  return { ...result, time, time_unit: timeUnit, true: truth, user, species_scores: matches }
}

/** One line on how a score over several runs was made, or null for one run. */
export function describeRuns (result, shown) {
  const runs = result.runs || []
  if (runs.length < 2) return null
  const run = runs[shown]
  const which = shown === worstRun(result) ? ', your worst' : ''
  return `Your score is the mean over ${runs.length} runs, one set of rate constants for all runs at each temperature. The charts show ${run.label} (${scoreText(run.score)}${which}).`
}

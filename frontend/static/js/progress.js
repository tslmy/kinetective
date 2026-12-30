// Best scores per puzzle, kept in the browser, without a DOM so it can be tested in Node.

/** Where the best scores are kept. */
export const PROGRESS_KEY = 'kinetective-progress'
/** A score at or above this solves a puzzle. */
export const PASS_MARK = 95

/**
 * A score as text, such as "97.3%". A score short of the pass mark is cut, not
 * rounded, so 94.96 doesn't read as a 95.0% that solves nothing.
 */
export const scoreText = (score, digits = 1) => {
  const scale = 10 ** digits
  const shown = score < PASS_MARK ? Math.floor(score * scale) / scale : score
  return `${shown.toFixed(digits)}%`
}

/** { puzzle name: best score } from `storage` (localStorage or a stand-in). */
export function loadProgress (storage) {
  try {
    return JSON.parse(storage.getItem(PROGRESS_KEY)) || {}
  } catch {
    return {}
  }
}

/**
 * Remember `score` for `name` if it beats the best so far.
 * Returns { best, solved, newlySolved }.
 */
export function recordScore (storage, name, score) {
  const progress = loadProgress(storage)
  const previous = progress[name] ?? 0
  const best = Math.max(previous, score)
  if (best > previous) {
    progress[name] = best
    try {
      storage.setItem(PROGRESS_KEY, JSON.stringify(progress))
    } catch {
      // Private browsing or a full storage: progress just isn't kept.
    }
  }
  return { best, solved: score >= PASS_MARK, newlySolved: score >= PASS_MARK && previous < PASS_MARK }
}

/** The puzzle after `name` in `catalog` (easiest first), or null at the end. */
export function nextPuzzle (catalog, name) {
  const i = catalog.findIndex((puzzle) => puzzle.name === name)
  return i >= 0 && i + 1 < catalog.length ? catalog[i + 1] : null
}

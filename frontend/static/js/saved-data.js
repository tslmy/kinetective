// Starting over: forgetting what the game keeps in this browser, without a DOM,
// so it can be tested in Node. Everything the game keeps starts with PREFIX:
//   kinetective-progress       best score per puzzle (progress.js)
//   kinetective-stars          most stars per puzzle (stars.js)
//   kinetective-bench:<name>   a puzzle's experiment runs (bench-store.js)
//   kinetective-plots:<name>   a puzzle's plots counted toward par (plots.js)
//   kinetective-hints:<name>   how many hints were taken on a puzzle (hints.js)
//   kinetective-tour-seen      the tour has run once (tour.js)
//   kinetective-color-mode     'light', 'dark' or 'auto' (color-mode.js)

import { benchKey } from './bench-store.js'
import { hintsKey } from './hints.js'
import { plotsKey } from './plots.js'
import { PROGRESS_KEY } from './progress.js'
import { STARS_KEY } from './stars.js'

export const PREFIX = 'kinetective-'

/** Take `name` out of the {puzzle: value} record under `key`; drop the record once it is empty. */
const forgetIn = (storage, key, name) => {
  let record
  try {
    record = JSON.parse(storage.getItem(key))
  } catch {
    record = null
  }
  if (!record || typeof record !== 'object' || !(name in record)) return
  delete record[name]
  if (Object.keys(record).length) storage.setItem(key, JSON.stringify(record))
  else storage.removeItem(key)
}

/**
 * Forget one puzzle: its runs, its plots toward par, its hints, its best score
 * and stars.
 * Other puzzles, light or dark mode and the tour stay as they are. Returns true if it
 * went through; storage that refuses leaves the puzzle as it was.
 */
export function forgetPuzzle (storage, name) {
  try {
    storage.removeItem(benchKey(name))
    storage.removeItem(plotsKey(name))
    storage.removeItem(hintsKey(name))
    forgetIn(storage, PROGRESS_KEY, name)
    forgetIn(storage, STARS_KEY, name)
    return true
  } catch {
    return false
  }
}

/**
 * Forget everything the game keeps in this browser, every puzzle, light
 * or dark mode and the tour included. Leaves anything else in the same storage alone. Returns
 * true if it went through.
 */
export function forgetEverything (storage) {
  try {
    const keys = []
    for (let i = 0; i < storage.length; i++) {
      const key = storage.key(i)
      if (key?.startsWith(PREFIX)) keys.push(key)
    }
    keys.forEach((key) => storage.removeItem(key))
    return true
  } catch {
    return false
  }
}

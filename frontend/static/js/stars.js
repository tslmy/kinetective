// stars.js: par and the star card, without a DOM, so it can be tested in Node.
//
// A solved puzzle earns up to three stars:
//   Solved      the score reached the pass mark;
//   Within par  the player plotted no more times than the puzzle's par;
//   Clean       no extra step that the curves can show.
// Each hint then takes one star away; showing the answer takes them all.

import { stepKey } from './hints.js'

/** Where the most stars per puzzle are kept. */
export const STARS_KEY = 'kinetective-stars'

/** A step counts as visible when taking it out moves the score by this many points. */
export const VISIBLE_CHANGE = 0.5

/** One {reactants, products} step from a table row's four picks (blank picks dropped). */
export const toStep = ([a, b, c, d]) => ({ reactants: [a, b].filter(Boolean), products: [c, d].filter(Boolean) })

/**
 * The player's steps that are not in the true mechanism, as indexes into
 * `playerSteps`. A step and its reverse are the same step; a step written twice
 * is listed once.
 */
export function extraSteps (trueSteps, playerSteps) {
  const truth = new Set(trueSteps.map(stepKey))
  const seen = new Set()
  const extras = []
  playerSteps.forEach((step, i) => {
    const key = stepKey(step)
    if (truth.has(key) || seen.has(key)) return
    seen.add(key)
    extras.push(i)
  })
  return extras
}

/**
 * Whether an extra step shows in the curves: the score with it and without it
 * differ. `without` is null when the answer could not be simulated without it,
 * which certainly shows.
 */
export const showsInCurves = (score, without) => without === null || Math.abs(score - without) >= VISIBLE_CHANGE

/**
 * The star card for a solved puzzle.
 * @param {Object} p
 * @param {number} p.plots plots counted so far (see plots.js)
 * @param {number} p.par the puzzle's par, in plots
 * @param {number} p.hints hints taken (3 once the answer was shown)
 * @param {boolean} p.clean no visible extra steps
 * @returns {{stars: {name: string, earned: boolean, text: string}[], total: number}}
 */
export function starCard ({ plots, par, hints, clean }) {
  const over = plots - par
  const stars = [
    { name: 'Solved', earned: true, text: 'your curves follow the true ones.' },
    {
      name: 'Within par',
      earned: over <= 0,
      text: over <= 0
        ? `${plots} ${plots === 1 ? 'submission' : 'submissions'}, par ${par}.`
        : `${over} ${over === 1 ? 'submission' : 'submissions'} over par this time.`
    },
    {
      name: 'Clean',
      earned: clean,
      text: clean ? 'no extra steps the curves can show.' : 'an extra step changes your curves; try leaving it out.'
    }
  ]
  const earned = stars.filter((star) => star.earned).length
  return { stars, total: Math.max(0, earned - hints) }
}

/** { puzzle name: most stars } from `storage` (localStorage or a stand-in). */
export function loadStars (storage) {
  try {
    return JSON.parse(storage.getItem(STARS_KEY)) || {}
  } catch {
    return {}
  }
}

/** Remember `total` stars for `name` if it beats the best so far. Returns the best. */
export function recordStars (storage, name, total) {
  const stars = loadStars(storage)
  const best = Math.max(stars[name] ?? 0, total)
  if (best > (stars[name] ?? -1)) {
    stars[name] = best
    try {
      storage.setItem(STARS_KEY, JSON.stringify(stars))
    } catch {
      // Private browsing or a full storage: stars just aren't kept.
    }
  }
  return best
}

/** Three stars as text, such as "★★☆". */
export const starText = (total) => '★'.repeat(total) + '☆'.repeat(3 - total)

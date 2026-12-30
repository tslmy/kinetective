// The lamp on the bench shines on the mix. A puzzle whose kinetics list
// light-driven steps runs them only while the lamp is on; the lamp is read when a
// run starts. Like the rest of the bench it starts afresh with each visit, on.

const DAY = 24 * 60 * 60

/** The game's free hint when a run without the lamp goes nowhere. */
export const LAMP_HINT = '“This mix could use some light.” (Free: it is about the lamp, not the chemistry.)'

/** Seconds until a run has made half of its total change, summed over species. */
export function halfTime ({ time, true: rows }) {
  const change = time.map((_, i) => rows.reduce((sum, row) => sum + Math.abs(row[i] - row[0]), 0))
  const half = change[change.length - 1] / 2
  return time[change.findIndex((c) => c >= half)]
}

/**
 * Whether the game should mention the lamp: it was off, the puzzle has steps that
 * light drives, and half of the run took over a day.
 */
export function needsLamp (puzzle, lampOn, result) {
  const light = puzzle.kinetics?.light ?? []
  return !lampOn && light.length > 0 && result.time_unit === 's' && halfTime(result) > DAY
}

/** The lamp's switch, on the play page's bench; whether it is pressed is whether the lamp is on. */
export const LAMP_SWITCH = '.piece-lamp .switch'

export const lampIsOn = () => document.querySelector(LAMP_SWITCH).getAttribute('aria-pressed') === 'true'

/** Turn the lamp on or off; lab.css shows it by the switch's state. */
export function toggleLamp () {
  const on = !lampIsOn()
  document.querySelector(LAMP_SWITCH).setAttribute('aria-pressed', String(on))
  document.querySelector('.lamp-state').textContent = on ? 'on' : 'off'
}

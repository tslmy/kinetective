// The experiment bench, without a DOM, so it can be tested in Node: how a run is
// described, and how several runs are lined up on one time axis.

const amountText = (value) => String(Number(value.toPrecision(3)))

/**
 * One line for a run, such as "Br2 1, H2 1, HBr 0.5 at 600 K, lamp on". Species
 * put in at 0 are left out; the lamp only if `lampOn` is given.
 */
export function describeRun (conditions, temperature, lampOn) {
  const mix = conditions.filter(({ amount }) => amount > 0)
    .map(({ name, amount }) => `${name} ${amountText(amount)}`)
  const lamp = lampOn === undefined ? '' : `, lamp ${lampOn ? 'on' : 'off'}`
  return `${mix.length ? mix.join(', ') : 'Nothing'} at ${Number(temperature.toFixed(2))} K${lamp}`
}

/**
 * Line up runs on one time axis: the table for uPlot.join, one per run, with time
 * first and one row per species after it.
 *
 * A run that settled before the slowest one is held at its last value until the
 * end, since its mix stays as it was. With `logTime`, time 0 is dropped, as a log
 * axis cannot show it.
 */
export function runTables (results, { logTime = false } = {}) {
  const end = Math.max(...results.map(({ time }) => time[time.length - 1]))
  return results.map(({ time, true: rows }) => {
    const keep = time.map((t, i) => i).filter((i) => !logTime || time[i] > 0)
    const last = time.length - 1
    const pad = time[last] < end
    const table = [keep.map((i) => time[i]), ...rows.map((row) => keep.map((i) => row[i]))]
    if (pad) {
      table[0].push(end)
      rows.forEach((row, s) => table[s + 1].push(row[last]))
    }
    return table
  })
}

/**
 * The runs a plot scores the player's mechanism against: every finished run, as
 * {label, temperature, conditions}. Empty if no run has finished.
 */
export function scoringRuns (runs) {
  return runs.filter((run) => run.result && run.mix)
    .map(({ label, mix }) => ({ label, temperature: mix.temperature, conditions: mix.conditions, lamp: mix.lamp }))
}

/**
 * A mix as one string, so equal mixes compare equal: the reaction temperature,
 * the lamp if the mix says, and each species put in with its amount and the
 * temperature it starts at. A species at 0 is the same as one left out.
 */
export const mixKey = ({ temperature, conditions, lamp }) => JSON.stringify([
  temperature,
  lamp ?? null,
  conditions.filter(({ amount }) => amount > 0)
    .map(({ name, amount, temperature }) => [name, amount, temperature ?? null])
    .sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0))
])

/** The run already on the bench with this very mix, or null. Its curves would be the same. */
export function matchingRun (runs, mix) {
  const key = mixKey(mix)
  return runs.find((run) => run.mix && mixKey(run.mix) === key) ?? null
}

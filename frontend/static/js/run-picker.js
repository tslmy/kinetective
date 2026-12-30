// Buttons to pick which run of a multi-run plot the charts show.
import { scoreText } from './progress.js'
import { describeRuns, showRun, worstRun } from './results.js'
/* global $ */

// The boxes the charts are drawn into. Other parts of a result pane, the run
// picker among them, also show in the chart views, so they carry the views'
// classes too; only these boxes are cleared and drawn into.
const CHARTS = 'div.charts'

/** The box in `$pane` that holds the charts of `view` ('individual' or 'combined'). */
export const chartBox = ($pane, view) => $pane.find(`${CHARTS}.view_${view}`)

/** Empty `$pane`'s chart boxes, so they draw again the next time they show. */
export const clearCharts = ($pane) => $pane.find(CHARTS).empty().removeData('drawn')

/**
 * A row of buttons, one per run with its score, for the result pane `$pane`.
 * `result` is the whole plot result; `onPick(shown)` gets the result with the
 * picked run's curves at the top level. Starts on the worst run. Returns null
 * for a result with one run.
 */
export function runPicker ($pane, result, onPick) {
  const runs = result.runs || []
  if (runs.length < 2) return null
  const $group = $('<div class="btn-group btn-group-sm flex-wrap" role="group" aria-label="Which run the charts show"></div>')
  const pick = (index) => {
    $group.find('button').removeClass('active').attr('aria-pressed', 'false')
    $group.find('button').eq(index).addClass('active').attr('aria-pressed', 'true')
    $pane.find('.runs-summary').text(describeRuns(result, index))
    onPick(showRun(result, index))
  }
  runs.forEach((run, index) => {
    $('<button type="button" class="btn btn-outline-secondary"></button>')
      .text(`${run.label}: ${scoreText(run.score)}`)
      .on('click', () => pick(index))
      .appendTo($group)
  })
  const start = worstRun(result)
  $group.find('button').eq(start).addClass('active').attr('aria-pressed', 'true')
  $pane.find('.runs-summary').text(describeRuns(result, start))
  // A block of its own: an inline button group would squeeze the charts beside it.
  return $('<div class="mb-2 view_individual view_combined"></div>').append($group)
}

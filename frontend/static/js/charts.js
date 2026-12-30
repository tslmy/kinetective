/* global uPlot, devicePixelRatio, getComputedStyle, matchMedia, requestAnimationFrame, Path2D */
import { speciesByMatch } from './results.js'
import { runTables } from './bench.js'
import { foldAxis, foldedTicks, quietStretches } from './fold.js'
import { resultCurves } from './chart-view.js'
import { hollow, markerFor, markerIndices, tracePath } from './markers.js'
import { showFormula } from './formula.js'
// Draws simulation results with uPlot. The true mechanism is a solid line and the
// player's is a dashed line in the same colour. Runs, and species on one chart,
// also differ by marker shape, so colour is never the only cue.

// uPlot sets a chart's title as plain text; this writes a formula's digits as
// subscripts, e.g. "Br2: 100% match" -> "Br<sub>2</sub>: 100% match".
function subscriptTitle (plot) {
  const title = plot.root.querySelector('.u-title')
  if (title) showFormula(title, title.textContent)
  return plot
}

// Categorical palette, in fixed order: dark enough for 3:1 or more against the
// analyzer's screen and the report's paper, which stay light in dark mode.
const PALETTE = [
  '#1d4ed8', '#c2410c', '#0f766e', '#7e22ce',
  '#a16207', '#be185d', '#15803d', '#475569'
]
// Past eight species there is no ninth distinguishable hue: those share grey
// and are told apart by the legend.
const OVERFLOW = '#6b7280'
const TRUE_COLOR = PALETTE[0]
const USER_COLOR = PALETTE[1]
/** The colour of the nth bench run, counted from 0. */
export const runColor = (n) => PALETTE[n % PALETTE.length]
const HEIGHT = 230
/** How many markers each curve gets across a chart. */
const MARKS = 7

/** A tick label with three significant figures, so 2e-10 does not read as 0. */
const tick = (value) => {
  if (value == null) return ''
  const rounded = Number(value.toPrecision(3))
  const tiny = rounded !== 0 && Math.abs(rounded) < 1e-3
  return tiny ? rounded.toExponential() : String(rounded)
}
const fmt = (value) => (value == null ? '–' : Number(value).toPrecision(4))

/** Axis and grid colours from the theme where the chart sits (the analyzer and the report stay light). */
const themeColor = (element, name, fallback) =>
  getComputedStyle(element).getPropertyValue(name).trim() || fallback

function baseOptions (title, width, height, timeUnit, element = document.documentElement) {
  const axis = themeColor(element, '--chart-axis', '#334155')
  const grid = { stroke: themeColor(element, '--chart-grid', '#e2e8f0'), width: 1 }
  return {
    title,
    width,
    height,
    scales: { x: { time: false } },
    axes: [
      { label: timeUnit ? `time (${timeUnit})` : 'time', stroke: axis, grid },
      // Radicals sit at 1e-9 or less, which uPlot's own tick labels round to 0.
      { label: 'concentration', stroke: axis, grid, size: 60, values: (u, splits) => splits.map(tick) }
    ],
    cursor: { drag: { x: true, y: false } },
    legend: { live: true }
  }
}

function line (label, color, dashed) {
  return { label, stroke: color, width: 2, dash: dashed ? [6, 4] : undefined, value: (u, v) => fmt(v) }
}

/**
 * A few markers of `shape` along a curve, spread evenly across the chart's width
 * whatever the time axis. `shift` (between -0.5 and 0.5) moves them along a
 * little, so markers of curves that run together don't sit on one another.
 */
function marked (series, shape, shift = 0) {
  const color = series.stroke
  series.points = {
    show: false,
    size: 9,
    width: 2,
    stroke: color,
    fill: hollow(shape) ? '#ffffff' : color,
    filter: (u, i) => {
      const width = u.over.clientWidth
      const targets = Array.from({ length: MARKS }, (_, k) => u.posToVal(width * (k + 0.5 + shift) / MARKS, 'x'))
      return markerIndices(u.data[0], u.data[i], targets)
    },
    paths: (u, i, i0, i1, indices) => {
      const path = new Path2D()
      const r = 4 * devicePixelRatio
      const ys = u.data[i]
      for (const k of indices ?? []) {
        if (ys[k] == null) continue
        tracePath(path, shape, u.valToPos(u.data[0][k], 'x', true), u.valToPos(ys[k], u.series[i].scale ?? 'y', true), r)
      }
      return { stroke: path, fill: path }
    }
  }
  return series
}

/** The marker shift of the nth curve: spread over -0.3 to 0.3. */
const shiftOf = (n) => ((n * 0.37) % 0.6) - 0.3

/**
 * A result's curves ready to draw with `logTime` or `fold`: the curves, the time
 * axis values to plot, the folded axis (or null) and the folded stretches. One
 * fold for all species of the result, so its charts line up.
 */
function curvesToDraw (result, { logTime, fold }) {
  const curves = resultCurves(result, { logTime })
  const { time } = curves
  const stretches = fold && !logTime ? quietStretches([time, ...curves.true, ...(curves.user ?? [])]) : []
  const axis = stretches.length ? foldAxis(stretches, time[time.length - 1] - time[0]) : null
  return { curves, shownTime: axis ? time.map(axis.toFolded) : time, axis, stretches }
}

/** Set up a chart's time axis for a log scale or a folded axis. */
function timeAxis (options, { logTime, axis }) {
  if (logTime) options.scales.x.distr = 3
  if (axis) foldedAxisOptions(options, axis)
}

/**
 * One small chart per species: true (solid) against the player's (dashed),
 * worst match first, with each species' match in its title. With `logTime`
 * the time axis is logarithmic; with `fold`, quiet stretches are folded away.
 * Returns the folded stretches, as drawRuns does.
 */
export function drawIndividual (container, result, { logTime = false, fold = false } = {}) {
  const grid = document.createElement('div')
  grid.className = 'chart-grid'
  container.appendChild(grid)
  const { curves, shownTime, axis, stretches } = curvesToDraw(result, { logTime, fold })
  const ordered = result.user ? speciesByMatch(result) : result.species.map((name, index) => ({ name, index, match: null }))
  ordered.forEach(({ name, index: i, match }) => {
    const cell = document.createElement('div')
    grid.appendChild(cell)
    const title = match === null ? name : `${name}: ${Math.round(match)}% match`
    const options = baseOptions(title, cell.clientWidth, HEIGHT, result.time_unit, container)
    options.series = [{ label: 'time', value: (u, v) => fmt(v) }, marked(line('true', TRUE_COLOR, false), 'circle')]
    const data = [shownTime, curves.true[i]]
    if (curves.user) {
      options.series.push(line('yours', USER_COLOR, true))
      data.push(curves.user[i])
    }
    timeAxis(options, { logTime, axis })
    // eslint-disable-next-line new-cap
    subscriptTitle(new uPlot(options, data, cell))
  })
  return stretches
}

/** All species on one chart, one colour per species. Options and return as drawIndividual. */
export function drawCombined (container, result, { logTime = false, fold = false } = {}) {
  const { curves, shownTime, axis, stretches } = curvesToDraw(result, { logTime, fold })
  const options = baseOptions('All species', container.clientWidth, HEIGHT * 2, result.time_unit, container)
  options.series = [{ label: 'time', value: (u, v) => fmt(v) }]
  const data = [shownTime]
  result.species.forEach((name, i) => {
    const color = PALETTE[i] || OVERFLOW
    options.series.push(marked(line(`${name} (true)`, color, false), markerFor(i), shiftOf(i)))
    data.push(curves.true[i])
    if (curves.user) {
      options.series.push(line(`${name} (yours)`, color, true))
      data.push(curves.user[i])
    }
  })
  timeAxis(options, { logTime, axis })
  // eslint-disable-next-line new-cap, no-new
  new uPlot(options, data, container)
  return stretches
}

/**
 * Options that draw a folded time axis: round ticks in real time, real times in
 * the legend, and a grey band with break marks where each quiet stretch sits.
 */
function foldedAxisOptions (options, axis) {
  options.axes[0].splits = (u, i, low, high) =>
    foldedTicks(axis, axis.fromFolded(low), axis.fromFolded(high), Math.max(2, Math.floor(u.bbox.width / devicePixelRatio / 70)))
      .map(axis.toFolded)
  options.axes[0].values = (u, splits) => splits.map((x) => tick(axis.fromFolded(x)))
  options.series[0].value = (u, v) => fmt(v == null ? v : axis.fromFolded(v))
  options.hooks = {
    drawAxes: [(u) => {
      const { ctx, bbox } = u
      ctx.save()
      for (const { at } of axis.folds) {
        const left = u.valToPos(at, 'x', true)
        const right = u.valToPos(at + axis.band, 'x', true)
        ctx.fillStyle = 'rgba(108, 117, 125, 0.12)'
        ctx.fillRect(left, bbox.top, right - left, bbox.height)
        // Two slanted strokes on the time axis: the usual mark of a broken axis.
        ctx.strokeStyle = '#6c757d'
        ctx.lineWidth = devicePixelRatio
        const y = bbox.top + bbox.height
        const h = 5 * devicePixelRatio
        for (const x of [left, right]) {
          ctx.beginPath()
          ctx.moveTo(x - h / 2, y + h)
          ctx.lineTo(x + h / 2, y - h)
          ctx.stroke()
        }
      }
      ctx.restore()
    }]
  }
}

/** How long a new run takes to draw itself in, as a pen on a chart drum would. */
const REPLAY_SECONDS = 4

/**
 * Draw series `series` of every plot in over REPLAY_SECONDS, left to right, one
 * of its time points at a time. They sit closer where things change, so quiet
 * stretches go by faster. Calls `onDone` at the end; returns a function that skips to the end,
 * or null when the reader prefers reduced motion and nothing moves.
 */
function replay (plots, series, onDone) {
  const full = plots.map((u) => u.data[series])
  const length = full[0].length
  // The new run's own time points, so it draws at its own pace on a shared axis.
  const own = full[0].flatMap((value, i) => (value == null ? [] : [i]))
  const show = (n) => plots.forEach((u, p) => {
    const data = u.data.slice()
    data[series] = full[p].map((value, i) => (i < n ? value : null))
    // Keep the scales of the full data; uPlot then needs telling to redraw.
    u.setData(data, false)
    u.redraw()
  })
  let done = false
  const finish = () => {
    if (done) return
    done = true
    show(length)
    onDone()
  }
  if (matchMedia('(prefers-reduced-motion: reduce)').matches) return null
  let start = null
  const frame = (now) => {
    if (done) return
    // Redrawn since (a run added, hidden or a switch flipped): this replay is over.
    if (!plots[0].root.isConnected) {
      done = true
      return
    }
    start ??= now
    const progress = (now - start) / (REPLAY_SECONDS * 1000)
    if (progress >= 1) return finish()
    show(own[Math.floor(progress * own.length)] ?? length)
    requestAnimationFrame(frame)
  }
  // uPlot sets its scales from the full data on its first draw; hiding the new
  // run before that would leave it off the scales.
  requestAnimationFrame(frame)
  return finish
}

/**
 * Bench runs: one chart per species, one solid line per run, all on one time
 * axis. `runs` is a list of {label, color, result}; with `logTime` the time axis
 * is logarithmic. With `fold` (and a linear axis), stretches where no curve of
 * any species moves are squeezed into thin grey bands. Returns the folded
 * stretches as [start, end] in real time (none when not folding).
 *
 * With `replay`, the last run draws itself in: `onReplay` gets a function that
 * skips to the end, and `onReplayDone` is called once it has drawn.
 */
export function drawRuns (container, runs, { logTime = false, fold = false, replay: replayLast = false, onReplay = () => {}, onReplayDone = () => {} } = {}) {
  container.replaceChildren()
  if (!runs.length) return []
  const { species, time_unit: timeUnit } = runs[0].result
  // One table per run on a shared time axis, then merged by time with uPlot.join:
  // run r's species s ends up at index 1 + r * species.length + s.
  const joined = uPlot.join(runTables(runs.map(({ result }) => result), { logTime }))
  const stretches = fold && !logTime ? quietStretches(joined) : []
  const time = joined[0]
  const axis = stretches.length ? foldAxis(stretches, time[time.length - 1] - time[0]) : null
  const shownTime = axis ? Array.from(time, axis.toFolded) : time
  const grid = document.createElement('div')
  grid.className = 'chart-grid'
  container.appendChild(grid)
  const plots = []
  species.forEach((name, s) => {
    const cell = document.createElement('div')
    grid.appendChild(cell)
    const options = baseOptions(name, cell.clientWidth, HEIGHT, timeUnit, container)
    options.series = [{ label: 'time', value: (u, v) => fmt(v) }]
      .concat(runs.map(({ label, color, marker }, r) => marked({ ...line(label, color, false), spanGaps: true }, marker ?? markerFor(r), shiftOf(r))))
    timeAxis(options, { logTime, axis })
    const data = [shownTime].concat(runs.map((run, r) => joined[1 + r * species.length + s]))
    // eslint-disable-next-line new-cap
    plots.push(subscriptTitle(new uPlot(options, data, cell)))
  })
  const skip = replayLast ? replay(plots, runs.length, onReplayDone) : null
  if (skip) onReplay(skip)
  return stretches
}

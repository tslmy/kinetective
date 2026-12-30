import { reverseDict, checkBalance, checkOverallBalance } from './shared.js'
import { drawIndividual, drawCombined, drawRuns, runColor } from './charts.js'
import { describeRun, matchingRun, scoringRuns } from './bench.js'
import { loadRuns, saveRuns } from './bench-store.js'
import { celebrate } from './celebrate.js'
import { axisOptions, holdHeight } from './chart-view.js'
import { describeFolds } from './fold.js'
import { showFormula } from './formula.js'
import { LAMP_HINT, LAMP_SWITCH, lampIsOn, needsLamp, toggleLamp } from './lamp.js'
import { dressBench, formulaHtml, formulaText, hotPlate, lamp, showMix, speciesPiece, wireKeys } from './lab-bench.js'
import { fitPapers } from './lab-paper.js'
import { markerFor, markerSvg } from './markers.js'
import { readNumber } from './numbers.js'
import { initHints, stepsOf } from './hints.js'
import { countPlot, loadPlots, plotKey } from './plots.js'
import { nextPuzzle, PASS_MARK, recordScore, scoreText } from './progress.js'
import { showRun, summarizeMatches, worstRun } from './results.js'
import { chartBox, clearCharts, runPicker } from './run-picker.js'
import { forgetPuzzle } from './saved-data.js'
import { extraSteps, loadStars, recordStars, showsInCurves, starCard, starText, toStep } from './stars.js'
import { startTour, startTourOnFirstVisit } from './tour.js'
/* global $, Sortable, bootstrap, cheet, Worker */

let puzzleData = null
let puzzleName = null
let currentViewType = 'individual'
let chartView = 'linear' // the time axis of every chart: 'linear', 'log' or 'folded'
const results = {} // jobID -> simulation result
const pending = {} // jobID -> button to re-enable
const benchRuns = [] // bench experiments, in the order they were run
let runCount = 0
const requests = {} // jobID -> the steps and runs it plotted, and the plot count, for the star card
let plotCount = 0 // plots counted toward par (see plots.js)
const checks = {} // id -> resolves with the score of a quiet re-run, or null
let hintsTaken = () => 0
const SPINNER = '<span class="spinner-border spinner-border-sm me-1" aria-hidden="true"></span>'

// One step in the notebook: a tick box, four blanks (reactants, then products),
// whether it balances, and a way to cross it out.
const emptyElementaryReaction = $(`
  <tr class="elementaryReaction">
    <td class="use"><label class="tick"><input type="checkbox" checked><span class="visually-hidden">Use this step</span></label></td>
    <td><select class="blank" aria-label="Reactant 1"><option value=""></option></select></td>
    <td class="sym" aria-hidden="true">+</td>
    <td><select class="blank" aria-label="Reactant 2"><option value=""></option></select></td>
    <td class="sym" aria-hidden="true">→</td>
    <td><select class="blank" aria-label="Product 1"><option value=""></option></select></td>
    <td class="sym" aria-hidden="true">+</td>
    <td><select class="blank" aria-label="Product 2"><option value=""></option></select></td>
    <td class="state"></td>
    <td class="remove"><button type="button" class="cross removeReaction" aria-label="Remove this step">×</button></td>
  </tr>
`)

/** The blank that a stamp fills next: the one picked last, while it is still on the page. */
let currentBlank = null
const pickBlank = (select) => {
  $('#elementaryReactionsTbody select.sel').removeClass('sel')
  currentBlank = select
  if (select) $(select).addClass('sel')
}

/** The next empty blank after `select` in reading order, or null. */
const nextEmptyBlank = (select) => {
  const all = $('#elementaryReactionsTbody select').toArray()
  return all.slice(all.indexOf(select) + 1).find((s) => !s.value) ?? null
}

/** Stamp a species into the picked blank (or the first empty one), then move on to the next empty blank. */
const stamp = (species) => {
  let target = currentBlank && document.contains(currentBlank) ? currentBlank : null
  target ??= $('#elementaryReactionsTbody select').toArray().find((s) => !s.value) ?? null
  if (!target) {
    addElementaryReaction()
    target = $('#elementaryReactionsTbody tr').last().find('select')[0]
  }
  $(target).val(species).trigger('change')
  pickBlank(nextEmptyBlank(target))
}

/** Number the steps' labels, so each blank and button says which step it belongs to. */
const labelSteps = () => {
  $('#elementaryReactionsTbody > tr').each(function (i) {
    const n = i + 1
    const names = ['Reactant 1', 'Reactant 2', 'Product 1', 'Product 2']
    $(this).find('select').each(function (j) { this.setAttribute('aria-label', `Step ${n}, ${names[j].toLowerCase()}`) })
    $(this).find('.tick .visually-hidden').text(`Use step ${n}`)
    $(this).find('.removeReaction').attr('aria-label', `Remove step ${n}`)
  })
}

const onSelectChange = function () {
  checkBalance($(this).closest('tr'))
  updatePlotButton()
}

const removeElementaryReaction = function () {
  $(this).closest('tr').remove()
  labelSteps()
  updatePlotButton()
}

const addElementaryReaction = () => {
  const newRow = emptyElementaryReaction.clone()
  $('#elementaryReactionsTbody').append(newRow)
  newRow.find('button.removeReaction').on('click', removeElementaryReaction)
  newRow.find('select').on('change', onSelectChange).on('focus', function () { pickBlank(this) })
  newRow.find('td>select').on('dragover', (e) => e.originalEvent.preventDefault())
  newRow.find('td>select').on('drop', function (e) {
    const species = e.originalEvent.dataTransfer.getData('species')
    if (species) $(this).val(species).trigger('change')
    e.originalEvent.preventDefault()
  })
  labelSteps()
}

// The simulator lives in a worker, which starts loading Python straight away.
// import.meta.resolve follows the page's import map, to the worker's versioned URL.
const worker = new Worker(import.meta.resolve('./worker.js'), { type: 'module' })
worker.onmessage = (event) => {
  const { type, id, text, result, message } = event.data
  if (type === 'status') {
    // A spinner while Python loads, so the first slow start doesn't look stuck.
    const loading = text.startsWith('Loading')
    $('#engineStatus').text(text).prepend(loading ? SPINNER : '')
  } else if (type === 'log') {
    const panel = $(`#${id} .view_info`)
    panel.text(panel.text() + text)
    panel.scrollTop(panel.prop('scrollHeight'))
  } else if (checks[id]) {
    const done = type === 'result' ? JSON.parse(result) : null
    checks[id](done?.user ? done.score : null)
    delete checks[id]
  } else if (type === 'result') {
    const run = benchRuns.find((r) => r.id === id)
    if (run) finishRun(run, JSON.parse(result))
    else finishJob(id, JSON.parse(result))
  } else if (type === 'error') {
    const run = benchRuns.find((r) => r.id === id)
    if (run) failRun(run, message)
    else failJob(id, message)
  }
}

const finishJob = (jobID, full) => {
  // The charts show one run at a time; the worst first.
  const result = full.runs ? showRun(full, worstRun(full)) : full
  results[jobID] = result
  const pane = $(`#${jobID}`)
  const $picker = runPicker(pane, full, (shown) => {
    results[jobID] = shown
    pane.find('.match-summary').text(summarizeMatches(shown) ?? '')
    redrawResults()
  })
  if ($picker) pane.find('.runs-summary').after($picker)
  pane.find('.report-foot').text(`Printed by the analyzer, ${new Date().toLocaleString()}`)
  if (!result.user) {
    pane.find('.report-head').after('<div class="alert alert-warning">Your mechanism could not be simulated. Only the true curves are shown; see Messages for details.</div>')
  }
  if (result.user) {
    const $verdict = verdict(result.score)
    pane.find('.report-head').after($verdict)
    pane.find('.fit-score').text(scoreText(result.score))
    pane.find('.verdict-stamp')
      .text(result.score >= PASS_MARK ? 'Accepted' : 'Major revision')
      .addClass(result.score >= PASS_MARK ? 'accepted' : 'revise')
      .removeClass('d-none')
    if (result.score >= PASS_MARK) {
      celebrate()
      showStars($verdict, jobID, result.score)
    }
  }
  // The verdict above already gives the score.
  pane.find('.match-summary').text(summarizeMatches(result) ?? '')
  $(`#${jobID}_nav`).text(`${requests[jobID].label} · ${scoreText(result.score)}`)
  setPlotLabel(pending[jobID], 'Submit for review')
  delete pending[jobID]
  updatePlotButton()
  if (currentViewType === 'info') setView('individual')
  else updateAllTabViews()
  document.getElementById('results').scrollIntoView({ behavior: 'smooth' })
}

/** A solved banner with a link to the next puzzle, or the best score so far and the pass mark. */
const verdict = (score) => {
  const { best, solved } = recordScore(window.localStorage, puzzleName, score)
  const $alert = $('<div class="alert" role="status"></div>')
  if (!solved) {
    return $alert.addClass('alert-info').text(`${scoreText(score)}. ${PASS_MARK}% or more solves the puzzle; your best so far is ${scoreText(best)}.`)
  }
  const next = nextPuzzle(JSON.parse($('#catalog').text()), puzzleName)
  $alert.addClass('alert-success').append($('<b></b>').text(`Solved! ${scoreText(score)} match. `))
  if (next) {
    $alert.append('Next: ', $('<a class="alert-link"></a>').attr('href', `play.html?puzzle=${encodeURIComponent(next.name)}`).text(`${next.title} (${next.difficulty})`))
  } else {
    $alert.append('That was the last puzzle. ', $('<a class="alert-link" href="./">Back to the list</a>'))
  }
  return $alert
}

/** Score some steps against the true mechanism without showing a tab; null if they fail. */
const scoreOf = (reactions, runs) => new Promise((resolve) => {
  const id = `check-${crypto.randomUUID()}`
  checks[id] = resolve
  worker.postMessage({ type: 'run', id, request: plotRequest(id, reactions, runs), puzzle: JSON.stringify(puzzleData) })
})

/**
 * The star card under a solved verdict. Clean needs one re-run per extra step,
 * without that step, to see whether the curves show it.
 */
const showStars = ($verdict, jobID, score) => {
  const { reactions, runs, plots } = requests[jobID]
  const counts = { plots, par: puzzleData.par, hints: hintsTaken() }
  const $body = $('<div class="card-body"><p class="text-secondary mb-0">Checking your steps for extras…</p></div>')
  $verdict.after($('<div class="card star-card mb-3"></div>').append($body))
  const extras = extraSteps(stepsOf(puzzleData), reactions.map(toStep))
  Promise.all(extras.map((i) => scoreOf(reactions.filter((_, j) => j !== i), runs))).then((scores) => {
    const card = starCard({ ...counts, clean: scores.every((without) => !showsInCurves(score, without)) })
    recordStars(window.localStorage, puzzleName, card.total)
    showBestStars()
    if (card.total === 3) celebrate(3)
    $body.empty().append(
      $('<p class="star-total mb-2"></p>').text(starText(card.total)).attr('aria-label', `${card.total} of 3 stars`),
      card.stars.map((star) => $('<p class="mb-1"></p>').toggleClass('text-secondary', !star.earned)
        .append($('<b></b>').text(`${star.earned ? '★' : '☆'} ${star.name}: `), document.createTextNode(star.text)))
    )
    if (counts.hints) {
      const cost = counts.hints === 3 ? 'You saw the answer, which costs all three stars.' : `${counts.hints} ${counts.hints === 1 ? 'hint' : 'hints'} taken, a star each.`
      $body.append($('<p class="small text-secondary mb-0 mt-2"></p>').text(cost))
    }
  })
}

/** How many submissions (plots) so far, against the puzzle's par. Runs are free. */
const showPlotCount = () => {
  $('#runCount').text(`${plotCount}, par ${puzzleData.par}`)
    .attr('aria-label', `${plotCount} so far, par ${puzzleData.par}`)
    .toggleClass('over-par', plotCount > puzzleData.par)
}

/** The sticky note's own words, keeping its small print. */
const setPlotLabel = ($button, html) => $button.find('.sticky-label').html(html)

/** The most stars this puzzle has earned in this browser, if it was ever solved. */
const showBestStars = () => {
  const best = loadStars(window.localStorage)[puzzleName]
  $('#bestStars').text(best === undefined ? 'not solved yet' : starText(best))
    .attr('aria-label', best === undefined ? null : `${best} of 3 stars`)
}

/**
 * Plot needs balanced steps, at least one finished run to score them against,
 * and no plot already under way.
 */
const updatePlotButton = () => {
  checkOverallBalance('#plotButton')
  if (!scoringRuns(benchRuns).length || Object.keys(pending).length) {
    $('#plotButton').addClass('disabled').prop('disabled', true)
  }
}

const failJob = (jobID, message) => {
  const pane = $(`#${jobID}`)
  pane.find('.report-head').after($('<div class="alert alert-danger"></div>').text(`The simulation failed: ${message}`))
  $(`#${jobID}_nav`).text(`${requests[jobID].label} · failed`)
  setPlotLabel(pending[jobID], 'Submit for review')
  delete pending[jobID]
  updatePlotButton()
  setView('info')
}

/**
 * Read the mix: the temperature, whether the lamp is on, and how much of
 * each species goes in (and how hot each starting species was). Every number field is read first, so a blank
 * or half-typed one ("1e") is pointed out here instead of failing deep inside the
 * simulator. Returns null after showing the errors.
 */
const readMix = ({ quiet = false } = {}) => {
  const errors = []
  const read = (input, label) => {
    const { value, error } = readNumber(input, label)
    if (!quiet) $(input).toggleClass('is-invalid', Boolean(error))
    if (error) errors.push(error)
    return value
  }
  const temperature = read($('#reactionTemperature')[0], 'The reaction temperature')
  const conditions = $.makeArray(
    $('#speciesRow > .species-chip').map(function () {
      const name = $(this).attr('data-species')
      const condition = { name, amount: read($('input.amount', this)[0], `The amount of ${name}`) }
      const fridge = $('input.temperature', this)[0]
      if (fridge) condition.temperature = read(fridge, `The temperature of ${name}`)
      return condition
    })
  )
  if (!quiet) $('#inputErrors').text(errors.join(' ')).toggleClass('d-none', errors.length === 0)
  if (!errors.length) showMix(conditions)
  return errors.length ? null : { temperature, conditions, lamp: lampIsOn() }
}

/**
 * The run experiment button stays off while the mix is one already on the bench:
 * the same mix gives the same curves, whatever steps are proposed.
 */
const updateRunButton = () => {
  const mix = readMix({ quiet: true })
  const same = mix && matchingRun(benchRuns, mix)
  $('#runExperimentButton').prop('disabled', Boolean(same))
    .text(same ? `Same as ${same.label}` : 'Start run')
    .attr('title', same ? `This mix has already run as ${same.label}; its curves are on the analyzer.` : null)
}

/** Run the true mechanism alone with this mix, and add it to the experiments. */
const runExperiment = () => {
  const mix = readMix()
  if (!mix || matchingRun(benchRuns, mix)) return
  const run = addRun({ number: runCount + 1, shown: true, mix, result: null })
  saveBench()
  document.getElementById('experiments').scrollIntoView({ behavior: 'smooth', block: 'start' })
  startRun(run)
}

/** Send a run to the simulator. */
const startRun = (run) => {
  worker.postMessage({
    type: 'experiment',
    id: run.id,
    request: JSON.stringify({ jobID: run.id, ...run.mix }),
    puzzle: JSON.stringify(puzzleData)
  })
}

/**
 * Add a run to the experiments table: a new one, or one saved on an earlier
 * visit ({number, shown, mix, result}). A run without a result shows as running.
 */
const addRun = ({ number, shown, mix, result }) => {
  runCount = Math.max(runCount, number)
  const run = {
    id: `run-${crypto.randomUUID()}`,
    number,
    label: `Run ${number}`,
    color: runColor(number - 1),
    marker: markerFor(number - 1),
    shown,
    lamp: mix.lamp,
    mix,
    result
  }
  benchRuns.push(run)
  const $row = $(`<tr id="${run.id}">
      <td class="run-show"><label class="tick-box"><input type="checkbox" aria-label="Show ${run.label}"></label></td>
      <td class="run-name" style="color: ${run.color}">${markerSvg(run.marker, run.color)}<span>${run.label}</span></td>
      <td class="run-mix"></td>
      <td class="run-remove"><button type="button" class="cross" aria-label="Remove ${run.label}">×</button></td>
    </tr>`)
  $row.find('.run-mix').html(formulaHtml(describeRun(mix.conditions, mix.temperature, mix.lamp)))
  if (!result) $row.find('.run-mix').append(`<span class="run-status">${SPINNER}running…</span>`)
  $row.find('input').prop('checked', shown).on('change', function () {
    run.shown = this.checked
    saveBench()
    drawBench()
  })
  $row.find('.cross').on('click', () => {
    benchRuns.splice(benchRuns.indexOf(run), 1)
    $row.remove()
    saveBench()
    drawBench()
    updateRunButton()
  })
  $('#runTbody').append($row)
  $('#bench').removeClass('d-none')
  updateRunButton()
  return run
}

/** Keep the runs for the next visit to this puzzle. */
const saveBench = () => {
  if (puzzleName) saveRuns(window.localStorage, puzzleName, benchRuns)
}

/** Bring back the runs of an earlier visit, running again any whose curves were not kept. */
const restoreBench = () => {
  const runs = loadRuns(window.localStorage, puzzleName).map(addRun)
  runs.filter((run) => !run.result).forEach(startRun)
  if (runs.length) drawBench()
}

/** Remove every run, here and in storage. */
const clearBench = () => {
  benchRuns.splice(0)
  $('#runTbody').empty()
  saveBench()
  drawBench()
  updateRunButton()
}

const finishRun = (run, result) => {
  run.result = result
  saveBench()
  $(`#${run.id} .run-status`).remove()
  drawBench(run)
  // Once, a free nudge when a run without the lamp went nowhere for want of light.
  if (needsLamp(puzzleData, run.lamp, result) && !$('#lampHint').length) {
    $('#hintList').append($('<li id="lampHint"></li>').text(LAMP_HINT))
  }
}

const failRun = (run, message) => {
  $(`#${run.id} .run-status`).addClass('failed').text(`failed: ${message}`)
}

/** Redraw the experiments' charts with the runs that are finished and shown. */
const drawBench = (finished) => {
  const runs = benchRuns.filter((run) => run.shown && run.result)
  $('#bench').toggleClass('d-none', benchRuns.length === 0)
  const scored = scoringRuns(benchRuns).length
  $('#plotScope').text(scored
    ? `Submitting fits your steps to ${scored > 1 ? `all ${scored} finished runs` : 'your finished run'} and scores ${scored > 1 ? 'each' : 'it'}.`
    : 'Start a run first: the review scores your steps against your runs.')
  updatePlotButton()
  // A run that has just finished draws itself in, unless Skip is pressed.
  const $skip = $('#skipReplay').addClass('d-none').off('click')
  const container = document.getElementById('runCharts')
  const folds = holdHeight(container, () => drawRuns(container, runs, {
    ...axisOptions(chartView),
    replay: Boolean(finished) && runs[runs.length - 1] === finished,
    onReplay: (skip) => $skip.removeClass('d-none').on('click', skip),
    onReplayDone: () => $skip.addClass('d-none')
  }))
  $('#bench .fold-note').text(runs.length ? describeFolds(folds, runs[0].result.time_unit) : '')
  if (!runs.length && benchRuns.some((run) => run.result)) {
    $('#runCharts').append('<p class="app-note">Tick a run to see its curves.</p>')
  }
}

/** A plot request: score `reactions` against the bench `runs`, which are its only mixes. */
const plotRequest = (jobID, reactions, runs) => JSON.stringify({
  jobID,
  reactions,
  temperature: runs[0].temperature,
  conditions: runs[0].conditions,
  lamp: runs[0].lamp,
  runs
})

const plot = function () {
  // Only checked reactions that are balanced.
  const reactions = Array.from($('#elementaryReactionsTbody>tr.bg-success-subtle'))
    .filter((row) => $(row).find('input[type="checkbox"]').prop('checked'))
    .map((row) => Array.from($(row).find('td > select')).map((select) => select.value))
  const runs = scoringRuns(benchRuns)
  if (!runs.length) return
  // A plot that would show something new counts toward par; the same steps
  // against the same runs again doesn't.
  const { plots, counted } = countPlot(window.localStorage, puzzleName, plotKey(reactions, runs))
  plotCount = plots
  showPlotCount()

  // Element ids must not start with a digit.
  const jobID = `job-${crypto.randomUUID()}`

  const $btn = $(this)
  $btn.prop('disabled', true)
  setPlotLabel($btn, `${SPINNER}Simulating…`)
  pending[jobID] = $btn
  const label = `Submission ${$('#result_nav > li').length + 1}`
  requests[jobID] = { reactions, runs, plots, label }
  if (!counted) $('#plotScope').text('Same steps and runs as an earlier submission, so this one doesn\'t count toward par.')

  $('#resultsPlaceholder').addClass('d-none')
  const stepList = reactions.map(([a, b, c, d]) => `${[a, b].filter(Boolean).map(formulaHtml).join(' + ')} → ${[c, d].filter(Boolean).map(formulaHtml).join(' + ')}`)
  $('#result_panels').append(`
    <div class="tab-pane" id="${jobID}" role="tabpanel" aria-labelledby="${jobID}_nav" tabindex="0">
      <div class="report-head">
        <div>
          <h3>Report on ${label.toLowerCase()}</h3>
          <p class="report-sub">${escapeHtml(puzzleData.title || puzzleName)} · ${reactions.length} step${reactions.length === 1 ? '' : 's'} · ${runs.length} run${runs.length === 1 ? '' : 's'}</p>
        </div>
        <p class="fit"><span>Fit to the data</span><b class="fit-score">…</b></p>
      </div>
      <ol class="report-steps">${stepList.map((step) => `<li>${step}</li>`).join('')}</ol>
      <p class="runs-summary view_individual view_combined"></p>
      <p class="match-summary view_individual view_combined"></p>
      <p class="fold-note view_individual view_combined"></p>
      <div class="charts view_individual"></div>
      <div class="charts view_combined"></div>
      <pre class="view_info job-log" tabindex="0" aria-label="Messages from the simulation"></pre>
      <p class="verdict-stamp d-none" aria-hidden="true"></p>
      <p class="report-foot"></p>
    </div>
  `)
  $('#result_nav').append(`
    <li class="nav-item" role="presentation">
      <button class="nav-link" id="${jobID}_nav" data-bs-toggle="tab" data-bs-target="#${jobID}" type="button" role="tab" aria-controls="${jobID}">${label} · reviewing…</button>
    </li>
  `)
  $(`#${jobID}_nav`).on('shown.bs.tab', updateAllTabViews).tab('show')
  setView('info')

  worker.postMessage({
    type: 'run',
    id: jobID,
    request: plotRequest(jobID, reactions, runs),
    puzzle: JSON.stringify(puzzleData)
  })
}

/** Type "cheat" to fill in the true mechanism. */
const cheat = () => {
  const reversedDict = reverseDict(puzzleData.coefficient_dict)
  for (const rxn of puzzleData.coefficient_array) {
    const slots = ['', '', '', '']
    let error = false
    for (const [key, coef] of Object.entries(rxn)) {
      const species = reversedDict[key]
      if (!species) continue
      if (coef === 1 || coef === 2) {
        if (slots[0] === '') {
          slots[0] = species
          if (coef === 2) slots[1] = species
        } else if (slots[1] === '') {
          slots[1] = species
        } else {
          error = true
          break
        }
      } else if (coef === -1 || coef === -2) {
        if (slots[2] === '') {
          slots[2] = species
          if (coef === -2) slots[3] = species
        } else if (slots[3] === '') {
          slots[3] = species
        } else {
          error = true
          break
        }
      }
    }
    if (!error) {
      addElementaryReaction()
      const row = $('#elementaryReactionsTbody > tr').last()
      const selects = $('td > select', row)
      for (let i = 0; i < 4; i++) $(selects[i]).val(slots[i])
      checkBalance(row)
    }
  }
  updatePlotButton()
}

const escapeHtml = (text) => $('<div>').text(text).html()

const initializePuzzle = (data) => {
  for (const key of Object.keys(data.coefficient_dict)) {
    emptyElementaryReaction.find('select').append(`<option value="${escapeHtml(key)}">${escapeHtml(formulaText(key))}</option>`)
  }
  addElementaryReaction()
  if (data.overall) showFormula(document.getElementById('overall'), data.overall)
  $('#difficulty').text(data.difficulty ?? '')
  // With published kinetics an amount of 1 is a partial pressure of 1 bar.
  const unit = data.kinetics ? ' (bar)' : ''
  // Starting species first, so players see what goes into the mix.
  const species = Object.keys(data.coefficient_dict)
  const ordered = species.filter((key) => data.reagents.includes(key))
    .concat(species.filter((key) => !data.reagents.includes(key)))
  // Any species can go in; only starting species sit in a container of their own
  // first, so only they have a temperature to be kept at.
  const $row = $('#speciesRow')
  for (const key of ordered) $row.append(speciesPiece(key, { reagent: data.reagents.includes(key), unit }))
  $row.append($('<div class="mix-station"></div>').append(hotPlate(), lamp()))
  // A puzzle with real kinetics suggests a temperature at which something happens.
  if (data.temperature) $('#reactionTemperature').val(data.temperature)
  wireKeys($row[0])
  dressBench($row[0])
  readMix({ quiet: true })
  $('#speciesRow .species-name').on('dragstart', function (evt) {
    evt.originalEvent.dataTransfer.setData('species', $(this).closest('.species-chip').attr('data-species'))
  })
  // A stamp per species in the notebook: tap a blank, then a stamp, or drag it.
  for (const key of species) {
    $('<button type="button" class="stamp" draggable="true"></button>')
      .html(`<span>${formulaHtml(key)}</span>`)
      .attr('aria-label', `Stamp ${formulaText(key)}`)
      .on('click', () => stamp(key))
      .on('dragstart', (evt) => evt.originalEvent.dataTransfer.setData('species', key))
      .appendTo('#stampRow')
  }
}

/** Show one view in every result tab, drawing charts the first time they are visible. */
const updateAllTabViews = () => {
  $('#result_panels .tab-pane').each(function () {
    const $pane = $(this)
    $pane.find('.view_individual, .view_combined, .view_info').hide()
    $pane.find(`.view_${currentViewType}`).show()
    const $view = chartBox($pane, currentViewType)
    const result = results[this.id]
    // uPlot needs a visible container to measure, so draw into the active tab only.
    if (result && currentViewType !== 'info' && $pane.hasClass('active') && !$view.data('drawn')) {
      $view.data('drawn', true)
      const draw = currentViewType === 'individual' ? drawIndividual : drawCombined
      const folds = draw($view.get(0), result, axisOptions(chartView))
      $pane.find('.fold-note').text(describeFolds(folds, result.time_unit))
    }
  })
}

/** Draw every result tab's charts again, keeping the page's height while they redraw. */
const redrawResults = () => holdHeight(document.getElementById('result_panels'), () => {
  $('#result_panels .tab-pane').each(function () { clearCharts($(this)) })
  updateAllTabViews()
})

/**
 * Show every chart, experiments and results alike, with one time axis view.
 * Every view switch on the page shows the same choice.
 */
const setChartView = (view) => {
  chartView = view
  $('[data-chart-view]').each(function () {
    const on = this.dataset.chartView === view
    $(this).toggleClass('active', on).attr('aria-pressed', String(on))
  })
  drawBench()
  redrawResults()
}

/** Forget this puzzle's runs, plots, hints, score and stars, then load it afresh. */
const startOver = () => {
  forgetPuzzle(window.localStorage, puzzleName)
  window.location.reload()
}

const setView = (viewType) => {
  currentViewType = viewType
  $(`#button_to_view_${viewType}`).prop('checked', true)
  updateAllTabViews()
}

const loadPuzzle = async () => {
  const name = new URLSearchParams(window.location.search).get('puzzle')
  if (!name) throw new Error('No puzzle was chosen.')
  const response = await fetch(`puzzles/${encodeURIComponent(name)}.json`)
  if (!response.ok) throw new Error(`There is no puzzle called "${name}".`)
  return { name, puzzle: await response.json() }
}

const sortableParams = { ghostClass: 'dragging-ghost', chosenClass: 'dragging', animation: 150 }

$(async () => {
  let loaded
  try {
    loaded = await loadPuzzle()
  } catch (error) {
    $('#loadError').text(`${error.message} Pick one from the list of puzzles.`).removeClass('d-none')
    return
  }
  puzzleData = loaded.puzzle
  puzzleName = loaded.name
  const title = puzzleData.title || loaded.name
  $('#puzzleTitle').text(title)
  document.title = `${title} | Kinetective`
  $('input[name="viewType"]').on('change', function () {
    setView($(this).val())
  })
  initializePuzzle(puzzleData)
  $('#addElementaryReaction').on('click', addElementaryReaction)
  $('#plotButton').on('click', plot)
  $('#runExperimentButton').on('click', runExperiment)
  $(document).on('input', '#speciesRow input', updateRunButton)
  $(LAMP_SWITCH).on('click', () => { toggleLamp(); updateRunButton() })
  $('[data-chart-view]').on('click', function () { setChartView(this.dataset.chartView) })
  $('#clearRunsButton').on('click', clearBench)
  const startOverModal = new bootstrap.Modal('#startOverModal')
  $('#startOverButton').on('click', () => startOverModal.show())
  $('#confirmStartOverButton').on('click', startOver)
  restoreBench()
  fitPapers()
  Sortable.create(document.getElementById('elementaryReactionsTbody'), { ...sortableParams, onEnd: labelSteps })
  Sortable.create(document.getElementById('result_nav'), sortableParams)
  cheet('c h e a t', cheat)
  const tutorial = puzzleData.difficulty === 'Tutorial'
  $('#tourButton').on('click', () => startTour(tutorial))
  startTourOnFirstVisit(window.localStorage, tutorial)
  hintsTaken = initHints(puzzleData, puzzleName, cheat)
  plotCount = loadPlots(window.localStorage, puzzleName).length
  showPlotCount()
  showBestStars()
})

import assert from 'node:assert/strict'
import { test } from 'node:test'

import { describeRuns, showRun, speciesByMatch, summarizeMatches, worstRun } from '../static/js/results.js'

const result = {
  species: ['NO', 'N2O2', 'Br2', 'NOBr'],
  user: [[], [], [], []],
  species_scores: [62.1, 40.5, 92.0, 0]
}

test('species are listed worst match first', () => {
  assert.deepEqual(speciesByMatch(result).map((s) => s.name), ['NOBr', 'N2O2', 'NO', 'Br2'])
})

test('species without a match go last', () => {
  const r = { ...result, species_scores: [null, 50, 10, null] }
  assert.deepEqual(speciesByMatch(r).map((s) => s.name), ['Br2', 'N2O2', 'NO', 'NOBr'])
})

test('the summary names the species that goes wrong first, then the worst of the others', () => {
  const chain = {
    species: ['A', 'B', 'C', 'D', 'E'],
    true: [[1, 0.5, 0.2], [0, 0.4, 0.1], [0, 0, 0.5], [0, 0, 0.1], [1, 1, 1]],
    user: [[1, 0.9, 0.3], [0, 0.4, 0.3], [0, 0, 0], [0, 0, 0], [1, 1, 1]],
    species_scores: [70, 60, 10, 0, 100]
  }
  assert.equal(
    summarizeMatches(chain),
    'First to go wrong: A (70% match). Look for a missing or wrong step that makes or uses it. Furthest off after that: D (0% match), C (10% match).'
  )
})

test('with one species off, the summary names only that one', () => {
  const one = { species: ['A', 'B'], true: [[1, 0], [0, 1]], user: [[1, 0.5], [0, 1]], species_scores: [50, 99] }
  assert.equal(summarizeMatches(one), 'First to go wrong: A (50% match). Look for a missing or wrong step that makes or uses it.')
})

test('a close answer gets a short line, and a failed one none', () => {
  assert.equal(summarizeMatches({ ...result, species_scores: [99, 98, 100, null] }), 'Every species follows the true curve closely.')
  assert.equal(summarizeMatches({ ...result, user: null }), null)
})

const multi = {
  species: ['A', 'B'],
  score: 60,
  runs: [
    { label: 'Run 1', score: 90, time: [0, 1], time_unit: 's', true: [[1, 0], [0, 1]], user: [[1, 0], [0, 1]], species_scores: [90, 90] },
    { label: 'Run 2', score: 30, time: [0, 2], time_unit: 's', true: [[2, 1], [0, 1]], user: [[2, 2], [0, 0]], species_scores: [40, 20] }
  ]
}

test('the worst run is the one with the lowest score', () => {
  assert.equal(worstRun(multi), 1)
  assert.equal(worstRun({ species: [] }), 0)
})

test('showing a run puts its curves on top and keeps the overall score', () => {
  const shown = showRun(multi, 0)
  assert.deepEqual(shown.time, [0, 1])
  assert.deepEqual(shown.species_scores, [90, 90])
  assert.equal(shown.score, 60)
  assert.equal(shown.runs, multi.runs)
})

test('a score over several runs says so, and names the run on the charts', () => {
  assert.equal(
    describeRuns(multi, 1),
    'Your score is the mean over 2 runs, one set of rate constants for all runs at each temperature. The charts show Run 2 (30.0%, your worst).'
  )
  assert.match(describeRuns(multi, 0), /Run 1 \(90\.0%\)\.$/)
  assert.equal(describeRuns({ ...multi, runs: multi.runs.slice(0, 1) }, 0), null)
})

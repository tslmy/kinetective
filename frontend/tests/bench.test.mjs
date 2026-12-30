import assert from 'node:assert/strict'
import { test } from 'node:test'

import { describeRun, matchingRun, runTables, scoringRuns } from '../static/js/bench.js'

test('a run is described by what went in and how hot', () => {
  const conditions = [
    { name: 'Br2', amount: 1, temperature: 298.15 },
    { name: 'H2', amount: 0.25 },
    { name: 'HBr', amount: 0 }
  ]
  assert.equal(describeRun(conditions, 600), 'Br2 1, H2 0.25 at 600 K')
  assert.equal(describeRun([{ name: 'X', amount: 1 / 3 }], 273.15), 'X 0.333 at 273.15 K')
  assert.equal(describeRun([{ name: 'X', amount: 0 }], 300), 'Nothing at 300 K')
})

test('a run says whether the lamp was on', () => {
  assert.equal(describeRun([{ name: 'Br2', amount: 1 }], 500, true), 'Br2 1 at 500 K, lamp on')
  assert.equal(describeRun([{ name: 'Br2', amount: 1 }], 500, false), 'Br2 1 at 500 K, lamp off')
})

const fast = { time: [0, 1, 2], true: [[1, 0.5, 0.4], [0, 0.5, 0.6]] }
const slow = { time: [0, 5, 10], true: [[1, 0.8, 0.5], [0, 0.2, 0.5]] }

test('a run that settles early is held at its last value until the slowest ends', () => {
  const [a, b] = runTables([fast, slow])
  assert.deepEqual(a, [[0, 1, 2, 10], [1, 0.5, 0.4, 0.4], [0, 0.5, 0.6, 0.6]])
  assert.deepEqual(b, [[0, 5, 10], [1, 0.8, 0.5], [0, 0.2, 0.5]])
})

test('a log time axis drops time 0', () => {
  const [a] = runTables([fast, slow], { logTime: true })
  assert.deepEqual(a, [[1, 2, 10], [0.5, 0.4, 0.4], [0.5, 0.6, 0.6]])
})

test('a plot scores against the finished runs only', () => {
  const mix = { temperature: 600, conditions: [{ name: 'Br2', amount: 1 }], lamp: true }
  const runs = [
    { label: 'Run 1', mix, result: {} },
    { label: 'Run 2', mix, result: null },
    { label: 'Run 3', mix: { ...mix, temperature: 700, lamp: false }, result: {} }
  ]
  assert.deepEqual(scoringRuns(runs), [
    { label: 'Run 1', temperature: 600, conditions: mix.conditions, lamp: true },
    { label: 'Run 3', temperature: 700, conditions: mix.conditions, lamp: false }
  ])
  assert.deepEqual(scoringRuns([]), [])
})

test('a mix already on the bench is found, whatever order its species are in', () => {
  const mix = {
    temperature: 600,
    conditions: [{ name: 'H2', amount: 1, temperature: 300 }, { name: 'Br2', amount: 1, temperature: 300 }]
  }
  const runs = [
    { label: 'Run 1', mix: { ...mix, temperature: 500 } },
    { label: 'Run 2', mix }
  ]
  const same = {
    temperature: 600,
    conditions: [{ name: 'Br2', amount: 1, temperature: 300 }, { name: 'HBr', amount: 0 }, { name: 'H2', amount: 1, temperature: 300 }]
  }
  assert.equal(matchingRun(runs, same).label, 'Run 2')
})

test('a mix that differs in any number is a new run', () => {
  const conditions = [{ name: 'Br2', amount: 1, temperature: 300 }, { name: 'HBr', amount: 0 }]
  const runs = [{ label: 'Run 1', mix: { temperature: 600, conditions } }]
  const changed = (i, change) => conditions.map((c, j) => (i === j ? { ...c, ...change } : c))
  assert.equal(matchingRun(runs, { temperature: 650, conditions }), null)
  assert.equal(matchingRun(runs, { temperature: 600, conditions: changed(0, { amount: 2 }) }), null)
  assert.equal(matchingRun(runs, { temperature: 600, conditions: changed(0, { temperature: 350 }) }), null)
  assert.equal(matchingRun(runs, { temperature: 600, conditions: changed(1, { amount: 0.5 }) }), null)
  assert.equal(matchingRun([], { temperature: 600, conditions }), null)
})

test('the lamp is part of the mix when the mix has one', () => {
  const conditions = [{ name: 'Br2', amount: 1 }]
  const runs = [{ label: 'Run 1', mix: { temperature: 600, conditions, lamp: true } }]
  assert.equal(matchingRun(runs, { temperature: 600, conditions, lamp: false }), null)
  assert.equal(matchingRun(runs, { temperature: 600, conditions, lamp: true }).label, 'Run 1')
})

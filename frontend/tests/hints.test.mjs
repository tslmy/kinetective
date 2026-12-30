import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { test } from 'node:test'

import { hintsKey, hintTexts, loadHints, missingStep, recordHints, stepKey, stepsOf, untouchedSpecies } from '../static/js/hints.js'

const bromine = JSON.parse(readFileSync(new URL('../../puzzles/Bromine.json', import.meta.url)))
const steps = stepsOf(bromine)
const step = (reactants, products) => ({ reactants, products })

test('steps are read from the coefficient array', () => {
  assert.equal(steps.length, 5)
  assert.deepEqual(steps[4], step(['H2'], ['H', 'H']))
  assert.deepEqual(steps[0], step(['Br2'], ['Br', 'Br']))
})

test('a step equals its reverse and any ordering', () => {
  assert.equal(stepKey(step(['H2', 'Br'], ['HBr', 'H'])), stepKey(step(['H', 'HBr'], ['Br', 'H2'])))
})

test('an empty table touches nothing, a full one touches everything', () => {
  assert.deepEqual(untouchedSpecies(steps, []).sort(), Object.keys(bromine.coefficient_dict).sort())
  assert.deepEqual(untouchedSpecies(steps, steps), [])
})

test('the missing step is the first one not yet written', () => {
  assert.equal(missingStep(steps, steps), undefined)
  assert.equal(missingStep(steps, steps.slice(0, 2)), steps[2])
  assert.equal(missingStep(steps, [steps[0], step(steps[1].products, steps[1].reactants)]), steps[2])
})

test('the ladder has three rungs', () => {
  const texts = hintTexts(steps, [])
  assert.equal(texts.length, 3)
  assert.match(texts[1], /5 steps/)
  assert.match(hintTexts(steps, steps)[2], /already written/)
})

test('hints taken outlast a reload, and the count never goes down', () => {
  const items = {}
  const storage = { getItem: (k) => items[k] ?? null, setItem: (k, v) => { items[k] = v } }
  assert.equal(loadHints(storage, 'Bromine'), 0)
  recordHints(storage, 'Bromine', 1)
  recordHints(storage, 'Bromine', 3)
  recordHints(storage, 'Bromine', 2)
  assert.equal(loadHints(storage, 'Bromine'), 3)
  assert.equal(loadHints(storage, 'Ethane'), 0)
})

test('an unreadable count or blocked storage counts as no hints', () => {
  for (const kept of ['{oops', '-1', '1.5', '']) {
    assert.equal(loadHints({ getItem: (k) => (k === hintsKey('Bromine') ? kept : null) }, 'Bromine'), 0)
  }
  const blocked = { getItem: () => { throw new Error('SecurityError') }, setItem: () => { throw new Error('SecurityError') } }
  assert.equal(loadHints(blocked, 'Bromine'), 0)
  recordHints(blocked, 'Bromine', 1)
})

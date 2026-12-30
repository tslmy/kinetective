import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { test } from 'node:test'

import { stepsOf } from '../static/js/hints.js'
import { extraSteps, loadStars, recordStars, showsInCurves, starCard, starText, toStep } from '../static/js/stars.js'

const bromine = JSON.parse(readFileSync(new URL('../../puzzles/Bromine.json', import.meta.url)))
const truth = stepsOf(bromine)

const memoryStorage = () => {
  const items = {}
  return { getItem: (k) => items[k] ?? null, setItem: (k, v) => { items[k] = String(v) } }
}

test('a table row becomes a step, blanks dropped', () => {
  assert.deepEqual(toStep(['Br2', '', 'Br', 'Br']), { reactants: ['Br2'], products: ['Br', 'Br'] })
})

test('true steps, reversed or reordered, are not extra', () => {
  const player = [toStep(['Br', 'Br', 'Br2', '']), toStep(['HBr', 'H', 'H2', 'Br'])]
  assert.deepEqual(extraSteps(truth, player), [])
})

test('a step not in the mechanism is extra, once even if written twice', () => {
  const player = [toStep(['Br2', '', 'Br', 'Br']), toStep(['H2', 'Br2', 'HBr', 'HBr']), toStep(['HBr', 'HBr', 'Br2', 'H2'])]
  assert.deepEqual(extraSteps(truth, player), [1])
})

test('an extra step counts only when taking it out moves the score', () => {
  assert.equal(showsInCurves(99.9, 99.8), false)
  assert.equal(showsInCurves(96, 99.5), true)
  assert.equal(showsInCurves(96, null), true)
})

test('three stars within par, clean and without hints', () => {
  const { stars, total } = starCard({ plots: 4, par: 5, hints: 0, clean: true })
  assert.deepEqual(stars.map((s) => s.earned), [true, true, true])
  assert.equal(total, 3)
  assert.equal(stars[1].text, '4 submissions, par 5.')
})

test('going over par loses only that star', () => {
  const { stars, total } = starCard({ plots: 6, par: 5, hints: 0, clean: true })
  assert.equal(stars[1].earned, false)
  assert.equal(stars[1].text, '1 submission over par this time.')
  assert.equal(total, 2)
})

test('each hint costs a star, down to none', () => {
  assert.equal(starCard({ plots: 1, par: 5, hints: 1, clean: true }).total, 2)
  assert.equal(starCard({ plots: 9, par: 5, hints: 3, clean: false }).total, 0)
})

test('the most stars are kept, and storage trouble does not break the game', () => {
  const storage = memoryStorage()
  assert.equal(recordStars(storage, 'Bromine', 2), 2)
  assert.equal(recordStars(storage, 'Bromine', 1), 2)
  assert.equal(recordStars(storage, 'Ethane', 0), 0)
  assert.deepEqual(loadStars(storage), { Bromine: 2, Ethane: 0 })
  assert.deepEqual(loadStars({ getItem: () => '{oops' }), {})
  const full = { getItem: () => null, setItem: () => { throw new Error('QuotaExceededError') } }
  assert.equal(recordStars(full, 'Oxygen', 3), 3)
})

test('stars as text', () => {
  assert.equal(starText(2), '★★☆')
})

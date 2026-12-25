import assert from 'node:assert/strict'
import { test } from 'node:test'

import { loadRuns, saveRuns } from '../static/js/bench-store.js'
import { loadHints, recordHints } from '../static/js/hints.js'
import { countPlot, loadPlots } from '../static/js/plots.js'
import { loadProgress, recordScore } from '../static/js/progress.js'
import { forgetEverything, forgetPuzzle } from '../static/js/saved-data.js'
import { loadStars, recordStars } from '../static/js/stars.js'
import { storedLamp, storeLamp } from '../static/js/lamp.js'
import { startTourOnFirstVisit } from '../static/js/tour.js'

/** localStorage in memory, with the length and key() that a full reset walks. */
const memoryStorage = (start = {}) => {
  const items = { ...start }
  return {
    items,
    get length () { return Object.keys(items).length },
    key: (i) => Object.keys(items)[i] ?? null,
    getItem: (k) => items[k] ?? null,
    setItem: (k, v) => { items[k] = String(v) },
    removeItem: (k) => { delete items[k] }
  }
}

const mix = { temperature: 300, conditions: [{ name: 'Br2', amount: 1, temperature: 273.15 }], lamp: true }

/** Play two puzzles the way the page does, so every kind of saved data is there. */
const played = () => {
  const storage = memoryStorage({ 'another-site-setting': 'keep me' })
  for (const puzzle of ['Bromine', 'Ethane']) {
    saveRuns(storage, puzzle, [{ number: 1, shown: true, mix, result: { time: [0, 1] } }])
    countPlot(storage, puzzle, 'plot 1')
    recordHints(storage, puzzle, 2)
    recordScore(storage, puzzle, 97)
    recordStars(storage, puzzle, 2)
  }
  storeLamp(storage, false)
  // The tour's first visit notes that it was seen; driver.js is stood in for.
  globalThis.driver = { js: { driver: () => ({ drive: () => {} }) } }
  startTourOnFirstVisit(storage, false)
  delete globalThis.driver
  return storage
}

test('starting a puzzle over forgets its runs, plots, hints, score and stars, and nothing else', () => {
  const storage = played()
  assert.equal(forgetPuzzle(storage, 'Bromine'), true)
  assert.deepEqual(loadRuns(storage, 'Bromine'), [])
  assert.deepEqual(loadPlots(storage, 'Bromine'), [])
  assert.equal(loadHints(storage, 'Bromine'), 0)
  assert.equal(loadProgress(storage).Bromine, undefined)
  assert.equal(loadStars(storage).Bromine, undefined)
  // The other puzzle, the lamp and the tour stay.
  assert.equal(loadRuns(storage, 'Ethane').length, 1)
  assert.equal(loadPlots(storage, 'Ethane').length, 1)
  assert.equal(loadHints(storage, 'Ethane'), 2)
  assert.equal(loadProgress(storage).Ethane, 97)
  assert.equal(loadStars(storage).Ethane, 2)
  assert.equal(storedLamp(storage, false), false)
  assert.equal(storage.getItem('kinetective-tour-seen'), '1')
  assert.equal(storage.getItem('another-site-setting'), 'keep me')
})

test('starting the last played puzzle over leaves no empty records behind', () => {
  const storage = played()
  forgetPuzzle(storage, 'Bromine')
  forgetPuzzle(storage, 'Ethane')
  assert.deepEqual(Object.keys(storage.items).sort(), ['another-site-setting', 'kinetective-lamp', 'kinetective-tour-seen'])
})

test('starting a puzzle that was never played over changes nothing', () => {
  const storage = played()
  const before = { ...storage.items }
  assert.equal(forgetPuzzle(storage, 'Oxygen'), true)
  assert.deepEqual(storage.items, before)
})

test('forgetting everything clears all the game keeps, and only that', () => {
  const storage = played()
  assert.ok(Object.keys(storage.items).length > 6)
  assert.equal(forgetEverything(storage), true)
  assert.deepEqual(storage.items, { 'another-site-setting': 'keep me' })
})

test('unreadable records and blocked storage do not throw', () => {
  const storage = memoryStorage({ 'kinetective-progress': '{not json', 'kinetective-stars': '[1]' })
  assert.equal(forgetPuzzle(storage, 'Bromine'), true)
  const blocked = { length: 1, key: () => { throw new Error('SecurityError') }, removeItem: () => { throw new Error('SecurityError') } }
  assert.equal(forgetPuzzle(blocked, 'Bromine'), false)
  assert.equal(forgetEverything(blocked), false)
})

import assert from 'node:assert/strict'
import { test } from 'node:test'

import { loadProgress, nextPuzzle, recordScore, scoreText } from '../static/js/progress.js'

const memoryStorage = () => {
  const items = {}
  return { getItem: (k) => items[k] ?? null, setItem: (k, v) => { items[k] = String(v) } }
}

test('the best score is kept, not the latest', () => {
  const storage = memoryStorage()
  recordScore(storage, 'Bromine', 60)
  recordScore(storage, 'Bromine', 40)
  assert.deepEqual(loadProgress(storage), { Bromine: 60 })
})

test('a puzzle is solved at 95% and newly solved only the first time', () => {
  const storage = memoryStorage()
  assert.deepEqual(recordScore(storage, 'Ethane', 94.9), { best: 94.9, solved: false, newlySolved: false })
  assert.deepEqual(recordScore(storage, 'Ethane', 99), { best: 99, solved: true, newlySolved: true })
  assert.deepEqual(recordScore(storage, 'Ethane', 97), { best: 99, solved: true, newlySolved: false })
})

test('unreadable or unwritable storage does not break the game', () => {
  assert.deepEqual(loadProgress({ getItem: () => '{oops' }), {})
  const full = { getItem: () => null, setItem: () => { throw new Error('QuotaExceededError') } }
  assert.equal(recordScore(full, 'Oxygen', 50).best, 50)
})

test('the next puzzle follows the catalog order', () => {
  const catalog = [{ name: 'A' }, { name: 'B' }]
  assert.equal(nextPuzzle(catalog, 'A').name, 'B')
  assert.equal(nextPuzzle(catalog, 'B'), null)
  assert.equal(nextPuzzle(catalog, 'Z'), null)
})

test('a score just short of the pass mark does not read as a pass', () => {
  assert.equal(scoreText(94.96), '94.9%')
  assert.equal(scoreText(94.96, 0), '94%')
  assert.equal(scoreText(95), '95.0%')
  assert.equal(scoreText(99.98), '100.0%')
  assert.equal(scoreText(0), '0.0%')
})

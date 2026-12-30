import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { test } from 'node:test'

import { halfTime, needsLamp } from '../static/js/lamp.js'

const bromine = JSON.parse(readFileSync(new URL('../../puzzles/Bromine.json', import.meta.url)))
const tutorial = JSON.parse(readFileSync(new URL('../../puzzles/NO2 to N2O4.json', import.meta.url)))

const run = (seconds) => ({
  time_unit: 's',
  time: [0, seconds / 2, seconds, 2 * seconds],
  true: [[1, 0.9, 0.5, 0.2], [0, 0.1, 0.5, 0.8]]
})

test('half time is when half of the total change is done', () => {
  assert.equal(halfTime(run(100)), 100)
})

test('The game mentions the lamp only for a slow run without it of a light-driven puzzle', () => {
  const twoDays = 2 * 24 * 3600
  assert.equal(needsLamp(bromine, false, run(twoDays)), true)
  assert.equal(needsLamp(bromine, true, run(twoDays)), false)
  assert.equal(needsLamp(bromine, false, run(60)), false)
  assert.equal(needsLamp(tutorial, false, run(twoDays)), false)
})

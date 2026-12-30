import assert from 'node:assert/strict'
import { test } from 'node:test'

import { fillLevel, formulaHtml, formulaText, mixTint, pieceFor, showMix } from '../static/js/lab-bench.js'
import { markerFor, markerIndices, MARKERS } from '../static/js/markers.js'
import { roundToBands } from '../static/js/lab-paper.js'

test('each species gets its own cylinder, the bromine bottle, or a flask', () => {
  assert.equal(pieceFor('Cl2'), 'gas-Cl2')
  assert.equal(pieceFor('Br2'), 'bottle')
  assert.equal(pieceFor('HBr'), 'flask')
})

test('formulas get subscripts in HTML and in plain text', () => {
  assert.equal(formulaHtml('Br2'), 'Br<sub>2</sub>')
  assert.equal(formulaText('N2O5'), 'N₂O₅')
  assert.equal(formulaHtml('<b>'), '&#60;b&#62;')
})

test('the mix takes the colour of its coloured species, diluted by the rest', () => {
  assert.equal(mixTint([{ name: 'H2', amount: 1 }]), null)
  const brown = mixTint([{ name: 'Br2', amount: 1 }])
  assert.deepEqual(brown.rgb, [162, 54, 11])
  const pale = mixTint([{ name: 'Br2', amount: 1 }, { name: 'H2', amount: 3 }])
  assert.ok(pale.strength < brown.strength)
  assert.equal(mixTint([{ name: 'Br2', amount: 0 }]), null)
})

test('glassware shows a little for any amount and is full from 2', () => {
  assert.equal(fillLevel(0), 0)
  assert.ok(fillLevel(0.01) > 0.1)
  assert.equal(fillLevel(2), 1)
  assert.equal(fillLevel(10), 1)
})

test('liquids get colours that rgb(… / alpha) accepts, and none show at 0', (t) => {
  const pieces = ['hotplate', 'Br2', 'HBr'].map((name) => {
    const vars = {}
    return { name, vars, style: { setProperty: (key, value) => { vars[key] = value } } }
  })
  const [mix, bromine, hbr] = pieces
  globalThis.CSS = { escape: String }
  globalThis.document = { querySelector: (selector) => pieces.find(({ name }) => selector.includes(name)) }
  t.after(() => { delete globalThis.CSS; delete globalThis.document })

  showMix([{ name: 'Br2', amount: 1 }, { name: 'HBr', amount: 0 }])
  for (const { vars } of pieces) assert.match(vars['--rgb'], /^\d+ \d+ \d+$/) // commas can't mix with the slash
  assert.equal(bromine.vars['--rgb'], '162 54 11')
  assert.deepEqual([mix.hidden, bromine.hidden, hbr.hidden], [false, false, true])

  showMix([{ name: 'Br2', amount: 0 }, { name: 'HBr', amount: 0 }])
  assert.ok(mix.hidden && bromine.hidden)
})

test('markers cycle through the shapes', () => {
  assert.equal(markerFor(0), MARKERS[0])
  assert.equal(markerFor(MARKERS.length), MARKERS[0])
  assert.equal(markerFor(1), MARKERS[1])
})

test('marked points are the nearest ones with a value, once each', () => {
  const xs = [0, 1, 2, 3, 4, 5]
  const ys = [1, null, 3, 4, null, null]
  assert.deepEqual(markerIndices(xs, ys, [0, 0.5, 1, 4.5]), [0, 2, 3])
  assert.deepEqual(markerIndices(xs, [null, null], [0]), [])
})

test('paper grows in whole bands of its ruled middle', () => {
  assert.equal(roundToBands(101, 25), 125)
  assert.equal(roundToBands(100, 25), 100)
  assert.equal(roundToBands(100, 0), 100)
})

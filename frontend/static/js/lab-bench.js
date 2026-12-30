/* global CSS */
// The bench on the play page: one rendered instrument per species, with real
// inputs over the instrument's own display and keys, plus the hot plate and
// the lamp. The pictures and the places of their controls come from
// art/render_all.py (see lab-art.js). Pure helpers first, so they can be tested
// in Node; the DOM is only touched by the functions that build or update pieces.
import { ART } from './lab-art.js'
import { formulaParts } from './formula.js'

const IMG = 'static/img/lab/'
// A url() in a custom property resolves against the stylesheet that uses it,
// so pictures named in CSS variables get the page's full address.
const IMG_URL = typeof document === 'undefined' ? IMG : new URL(IMG, document.baseURI).href

/** Colours that species show in the glassware; everything else is colourless. */
export const SPECIES_COLOURS = {
  Br2: [162, 54, 11],
  NO2: [138, 59, 18],
  Cl2: [182, 196, 58],
  I2: [92, 24, 72]
}

/** Which picture stands for a species: its own gas cylinder, the bromine bottle, or a flask. */
export function pieceFor (name) {
  if (ART.bench[`gas-${name}`]) return `gas-${name}`
  if (name === 'Br2') return 'bottle'
  return 'flask'
}

/** Where the name plate and the "kept at" tag go on each kind of piece, in percent of its height. */
const TAGS = {
  gas: { name: 39.5, kept: 56 },
  bottle: { name: 45, kept: 64 },
  flask: { name: 50, kept: 30 },
  hotplate: { name: 84 },
  lamp: { name: 90 }
}
const kindOf = (piece) => piece.replace(/-.*/, '')

/** A formula as HTML with its digits as subscripts, e.g. "Br2" -> "Br<sub>2</sub>". */
export function formulaHtml (text) {
  const escape = (s) => s.replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`)
  return formulaParts(text).map(({ text: t, sub }) => (sub ? `<sub>${escape(t)}</sub>` : escape(t))).join('')
}

/** A formula as plain text with Unicode subscripts, for labels read aloud or shown in attributes. */
export function formulaText (text) {
  const SUB = '₀₁₂₃₄₅₆₇₈₉'
  return formulaParts(text).map(({ text: t, sub }) => (sub ? [...t].map((d) => SUB[d]).join('') : t)).join('')
}

/**
 * The colour of a mix in the flask on the hot plate: an amount-weighted blend of
 * the coloured species, and how strongly it shows (0 to 1). Colourless species
 * dilute it. Returns null when nothing in the mix has a colour.
 */
export function mixTint (conditions) {
  const total = conditions.reduce((sum, c) => sum + Math.max(0, c.amount || 0), 0)
  let coloured = 0
  const rgb = [0, 0, 0]
  for (const { name, amount } of conditions) {
    const colour = SPECIES_COLOURS[name]
    if (!colour || !(amount > 0)) continue
    coloured += amount
    colour.forEach((v, i) => { rgb[i] += v * amount })
  }
  if (!coloured || !total) return null
  return { rgb: rgb.map((v) => Math.round(v / coloured)), strength: Math.min(0.85, 0.25 + 0.6 * coloured / total) }
}

/** How full a bottle or flask looks for an amount: a little for any amount, full from 2. */
export const fillLevel = (amount) => (amount > 0 ? Math.min(1, 0.15 + 0.425 * amount) : 0)

const rect = ([x, y, w, h]) => `left:${x}%;top:${y}%;width:${w}%;height:${h}%`

const picture = (name, eager) => `
  <picture class="piece-pic">
    <source type="image/webp" srcset="${IMG}${name}.webp">
    <img src="${IMG}${name}.png" alt="" ${eager ? '' : 'loading="lazy" '}decoding="async">
  </picture>`

/** The style that sizes a piece and puts its ground line on the bench. */
const pieceStyle = (art) => `--w:${art.cm[0]};--h:${art.cm[1]};--gy:${art.ground[1]}`

const keys = (controls, label, step) => `
  <button type="button" class="key" data-step="-${step}" tabindex="-1" style="${rect(controls.minus)}" aria-label="Less ${label}"></button>
  <button type="button" class="key" data-step="${step}" tabindex="-1" style="${rect(controls.plus)}" aria-label="More ${label}"></button>`

let ids = 0

/**
 * A species on the bench: the species-chip that play.js reads (data-species,
 * input.amount and, for a starting species, input.temperature), drawn as its
 * instrument. `unit` is ' (bar)' or ''.
 */
export function speciesPiece (name, { reagent, unit }) {
  const piece = pieceFor(name)
  const art = ART.bench[piece]
  const c = art.controls
  const kind = kindOf(piece)
  const tags = TAGS[kind]
  const id = `amount-${++ids}`
  const label = formulaText(name)
  const unitText = unit.replace(/[ ()]/g, '')
  const mask = ART.masks[piece]
  const liquid = mask
    ? `<div class="liquid" aria-hidden="true" style="--mask:url(${IMG_URL}${piece}-mask.png);--floor:${mask.inside[0]};--top:${mask.inside[1]}"></div>`
    : ''
  const kept = reagent
    ? `<label class="kept" style="top:${tags.kept}%">Kept at <input class="temperature" type="number" inputmode="decimal" value="273.15" min="0" step="any" aria-label="Temperature ${label} is kept at, in kelvin"> K</label>`
    : ''
  return `
    <div class="species-chip piece piece-${kind} ${reagent ? 'reactant' : 'nonReactant'}" data-species="${name.replace(/"/g, '&quot;')}" data-piece="${piece}" style="${pieceStyle(art)}">
      <div class="piece-art">
        ${picture(piece, true)}
        ${liquid}
        ${unitText ? `<span class="unit" aria-hidden="true" style="${rect(c.unit)}"><span>${unitText}</span></span>` : ''}
        <div class="lcd" style="${rect(c.lcd)}">
          <input class="amount" id="${id}" type="number" inputmode="decimal" value="${reagent ? 1 : 0}" min="0" step="0.1" aria-label="Amount of ${label}${unitText ? ` in ${unitText}` : ''}">
        </div>
        ${keys(c, label, 0.1)}
        <span class="tag species-name" draggable="true" style="top:${tags.name}%" title="Drag onto a step in the notebook to use ${label} there">${formulaHtml(name)}${reagent ? '<span class="start">start</span>' : ''}</span>
        ${kept}
      </div>
    </div>`
}

/** The hot plate, which holds the mix and sets its temperature (#reactionTemperature). */
export function hotPlate () {
  const art = ART.bench.hotplate
  const c = art.controls
  const mask = ART.masks.hotplate
  return `
    <div class="piece piece-hotplate" style="${pieceStyle(art)}">
      <div class="piece-art">
        ${picture('hotplate', true)}
        <div class="liquid mix" aria-hidden="true" style="--mask:url(${IMG_URL}hotplate-mask.png);--floor:${mask.inside[0]};--top:${mask.inside[1]}"></div>
        <div class="lcd amber" style="${rect(c.lcd)}">
          <input id="reactionTemperature" type="number" inputmode="decimal" value="300" min="0" step="any" aria-label="Temperature of the mix on the hot plate, in kelvin">
        </div>
        ${keys(c, 'heat', 10)}
        <span class="tag" style="top:${TAGS.hotplate.name}%" aria-hidden="true">Hot plate · K</span>
      </div>
    </div>`
}

/** The lamp that shines on the mix, for the reactions light drives (see lamp.js). It starts on. */
export function lamp () {
  const art = ART.bench['lamp-on']
  return `
    <div class="piece piece-lamp" style="${pieceStyle(art)}">
      <div class="piece-art">
        <div class="lamp-on">${picture('lamp-on', true)}</div>
        <div class="lamp-off">${picture('lamp-off', true)}</div>
        <button type="button" class="switch" aria-pressed="true" style="${rect(art.controls.switch)}" title="The lamp on the mix: light drives some reactions">
          <span class="visually-hidden">Lamp</span>
        </button>
        <span class="tag" style="top:${TAGS.lamp.name}%">Lamp <span class="lamp-state">on</span></span>
      </div>
    </div>`
}

/** Show the mix's colour in the flask on the hot plate, and each bottle's and flask's fill. */
export function showMix (conditions) {
  const tint = mixTint(conditions)
  const total = conditions.reduce((sum, c) => sum + Math.max(0, c.amount || 0), 0)
  const mix = document.querySelector('.piece-hotplate .liquid')
  if (mix) {
    mix.style.setProperty('--level', total > 0 ? 0.55 : 0)
    mix.style.setProperty('--rgb', tint ? tint.rgb.join(',') : '205,220,230')
    mix.style.setProperty('--alpha', tint ? tint.strength : 0.35)
  }
  for (const { name, amount } of conditions) {
    const liquid = document.querySelector(`.species-chip[data-species="${CSS.escape(name)}"] .liquid`)
    if (!liquid) continue
    const colour = SPECIES_COLOURS[name]
    liquid.style.setProperty('--level', fillLevel(amount))
    liquid.style.setProperty('--rgb', colour ? colour.join(',') : '205,220,230')
    liquid.style.setProperty('--alpha', colour ? 0.88 : 0.35)
  }
}

/**
 * The − and + keys on each display. They step the number in its input and fire
 * `input`, as typing would; they stay out of the tab order, since the input's own
 * arrow keys do the same.
 */
/** Size the shelf's picture: one tile of wall and worktop per line of pieces. */
export function dressBench (shelf) {
  const bd = ART.backdrop
  shelf.style.setProperty('--bd-w', bd.cm[0])
  shelf.style.setProperty('--bd-h', bd.cm[1])
  shelf.style.setProperty('--bd-below', bd.below)
}

export function wireKeys (root) {
  root.addEventListener('click', (event) => {
    const key = event.target.closest('.key')
    if (!key) return
    const input = key.parentElement.querySelector('.lcd input')
    const step = Number(key.dataset.step)
    const value = Number(input.value) || 0
    input.value = String(Math.max(0, Math.round((value + step) * 1000) / 1000))
    input.dispatchEvent(new Event('input', { bubbles: true }))
  })
}

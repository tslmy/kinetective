import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { test } from 'node:test'
import vm from 'node:vm'

const script = readFileSync(new URL('../static/js/color-mode.js', import.meta.url), 'utf8')

/** Load the script as a page does. `choose` picks from the control, `system` flips the system's setting. */
const open = (storage, prefersDark) => {
  const page = {}
  const on = {}
  const media = { matches: prefersDark, addEventListener: (_, run) => { on.system = run } }
  const select = { addEventListener: (_, run) => { on.choose = run } }
  vm.runInNewContext(script, {
    window: { localStorage: storage, matchMedia: () => media },
    document: {
      documentElement: { setAttribute: (_, theme) => { page.theme = theme } },
      addEventListener: (_, run) => { on.ready = run },
      getElementById: () => select
    }
  })
  page.before = page.theme // set before the page is ready, so there is no flash
  on.ready()
  return Object.assign(page, {
    select,
    choose: (mode) => { select.value = mode; on.choose() },
    system: (dark) => { media.matches = dark; on.system() }
  })
}

const memoryStorage = (items = {}) => ({ getItem: (k) => items[k] ?? null, setItem: (k, v) => { items[k] = v } })

test('the page follows the system until a mode is chosen, then stays as chosen', () => {
  const storage = memoryStorage()
  assert.equal(open(storage, false).before, 'light')
  const page = open(storage, true)
  assert.deepEqual([page.before, page.select.value], ['dark', 'auto'])
  page.system(false)
  assert.equal(page.theme, 'light')
  page.choose('dark')
  assert.equal(page.theme, 'dark')
  const next = open(storage, false)
  assert.deepEqual([next.before, next.select.value], ['dark', 'dark'])
  next.choose('auto')
  assert.equal(next.theme, 'light')
  assert.equal(open(storage, true).before, 'dark')
})

test('a look saved when the lamp set it is kept, until a mode is chosen', () => {
  assert.equal(open(memoryStorage({ 'kinetective-lamp': 'out' }), false).before, 'dark')
  assert.equal(open(memoryStorage({ 'kinetective-lamp': 'lit' }), true).before, 'light')
  assert.equal(open(memoryStorage({ 'kinetective-lamp': 'out', 'kinetective-color-mode': 'light' }), true).before, 'light')
})

test('blocked storage still lets the mode be chosen for the page', () => {
  const refuse = () => { throw new Error('SecurityError') }
  const page = open({ getItem: refuse, setItem: refuse }, true)
  assert.equal(page.before, 'dark')
  page.choose('light')
  assert.equal(page.theme, 'light')
})

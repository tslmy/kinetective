// Light and dark mode: Bootstrap's colour modes, with the choices its docs offer
// (https://getbootstrap.com/docs/5.3/customize/color-modes/). The page's head loads
// this as a plain script, so the mode is set before the page is drawn.

(() => {
  const KEY = 'kinetective-color-mode'
  const system = window.matchMedia('(prefers-color-scheme: dark)')
  let mode = 'auto'
  try {
    // Until December 2026 the bench's lamp set the mode, so its saved setting still counts.
    mode = window.localStorage.getItem(KEY) ??
      { lit: 'light', out: 'dark' }[window.localStorage.getItem('kinetective-lamp')] ?? mode
  } catch {
    // Storage blocked: follow the system.
  }
  const show = () => {
    const shown = mode === 'auto' ? (system.matches ? 'dark' : 'light') : mode
    document.documentElement.setAttribute('data-bs-theme', shown)
  }
  show()
  system.addEventListener('change', show)
  document.addEventListener('DOMContentLoaded', () => {
    const select = document.getElementById('colorMode')
    select.value = mode
    select.addEventListener('change', () => {
      mode = select.value
      show()
      try {
        window.localStorage.setItem(KEY, mode)
      } catch {
        // The choice lasts until the page is left.
      }
    })
  })
})()

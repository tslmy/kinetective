/* global bootstrap */
import { loadProgress, PASS_MARK, scoreText } from './progress.js'
import { forgetEverything } from './saved-data.js'
import { loadStars, starText } from './stars.js'

// Mark each puzzle card with the best score and stars kept in this browser.
const progress = loadProgress(window.localStorage)
const stars = loadStars(window.localStorage)
for (const card of document.querySelectorAll('.puzzle-card')) {
  const best = progress[card.dataset.puzzle]
  if (best === undefined) continue
  const badge = card.querySelector('.progress-badge')
  const text = `${best >= PASS_MARK ? 'Solved,' : 'Best'} ${scoreText(best, 0)}`
  const earned = stars[card.dataset.puzzle]
  badge.textContent = earned === undefined ? text : `${text} ${starText(earned)}`
  if (earned !== undefined) badge.setAttribute('aria-label', `${text}, ${earned} of 3 stars`)
  badge.classList.remove('d-none')
}

// Start over: forget everything, after the player confirms, and show the list afresh.
const modal = new bootstrap.Modal('#startOverModal')
document.getElementById('startOverButton').addEventListener('click', () => modal.show())
document.getElementById('confirmStartOverButton').addEventListener('click', () => {
  forgetEverything(window.localStorage)
  window.location.reload()
})

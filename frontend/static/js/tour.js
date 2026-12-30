/* global driver */
// A guided first run with driver.js (https://driverjs.com/). On the tutorial
// puzzle the player builds the answer step by step; elsewhere it is a short tour.

const SEEN_KEY = 'kinetective-tour-seen'

const overview = {
  element: '#overall',
  popover: { title: 'The reaction to explain', description: 'This is what happens overall. Your job is to find the elementary steps that make it happen.' }
}
const species = {
  element: '#speciesRow',
  popover: { title: 'The bench', description: 'Each species has its own instrument. Species marked <b>start</b> go into the mix: set how much on its display, and how cold it is kept on its tag. You can also add some of any other species. The hot plate sets the temperature of the mix, and the lamp shines on it.' }
}
const results = {
  element: '#results',
  popover: { title: 'Read the review', description: 'Each submission gets a report with its score. Solid curves are the real mechanism and dashed ones are yours, worst match first. 95% or more solves the puzzle.' }
}

/** The steps of the tour: hands-on for the tutorial puzzle, a quick look otherwise. */
export function tourSteps (tutorial) {
  if (!tutorial) {
    return [
      overview,
      species,
      {
        element: '#experimentControls',
        popover: { title: 'Experiment first', description: 'Start run runs only the real mechanism with the mix on the bench, and it is free. Change the amounts, the temperature or the lamp and run again: every run joins the same charts, with its own colour and marker, so you can see what each change does. Linear, Log and Folded change how the charts show time.' }
      },
      {
        element: '#elementaryReactions',
        popover: { title: 'Your mechanism', description: 'Each line in the notebook is one elementary step: up to two species react to give up to two species. Fill the blanks from their lists, or tap a blank and then a species stamp. A step is marked balanced when its atoms add up. Add a line for each step you suspect.' }
      },
      {
        element: '#plotButton',
        popover: { title: 'Test your steps', description: 'Submit for review fits your steps to every run and scores how closely they follow the real curves in each. One set of rate constants has to explain every run at a temperature. Each new submission counts toward par, so experiment until you are sure.' }
      },
      results
    ]
  }
  return [
    { ...overview, popover: { ...overview.popover, description: 'Two NO₂ molecules end up as one N₂O₄. Find the elementary step that does it.' } },
    species,
    {
      element: '#runExperimentButton',
      advanceOn: 'click',
      popover: { title: 'Start a run', description: 'Start run shows the real curves for the mix on the bench. It is free, and the first run downloads Python, so give it a moment.', instruction: 'Press Start run.', showButtons: ['close'] }
    },
    {
      element: '#elementaryReactionsTbody tr:first-child',
      advanceOn: { event: 'change', when: (row) => row.classList.contains('bg-success-subtle') },
      popover: {
        title: 'Write a step',
        description: 'Each line is one elementary step. It is marked balanced when its atoms add up.',
        instruction: 'Make this line read NO₂ + NO₂ → N₂O₄: tap each blank, then a stamp.',
        showButtons: ['close']
      }
    },
    {
      element: '#plotButton',
      advanceOn: 'click',
      popover: { title: 'Test your step', description: 'Submit for review fits your step to your run and draws its curves beside the real ones. Each new submission counts toward par.', instruction: 'Press Submit for review.', showButtons: ['close'] }
    },
    {
      // The banner that says whether the try solved the puzzle.
      element: '#result_panels .tab-pane.active .alert',
      waitForElement: 120000,
      popover: { title: 'Your review', description: 'The reviewer says whether you solved it: 95% or more does. Solid curves are the real mechanism and dashed ones are yours. Real puzzles take several steps: add a line for each one you suspect, then submit again.' }
    }
  ]
}

/** Run the tour now. */
export function startTour (tutorial) {
  driver.js.driver({ showProgress: true, steps: tourSteps(tutorial) }).drive()
}

/** Run the tour once per browser, on the first puzzle a player opens. */
export function startTourOnFirstVisit (storage, tutorial) {
  try {
    if (storage.getItem(SEEN_KEY)) return
    storage.setItem(SEEN_KEY, '1')
  } catch {
    return
  }
  startTour(tutorial)
}

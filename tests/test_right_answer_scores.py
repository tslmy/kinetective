"""The right answer must solve a puzzle whatever the player put on the bench.

Any species can go into a mix, radicals included, and every finished run counts
in the score. Each case here once scored under 95 with every true step written
down, could not be simulated, or never came back.
"""

import json

import numpy as np
import pytest

from game.simulate import simulate, species_match
from kernel.engine.experiment_class import Experiment
from tests.test_puzzles_end_to_end import load_puzzle, reactions_from_coefficients
from tests.test_score_runs import mix, request


def score(name, mixes, temperature=None, reactions=None):
    puzzle = load_puzzle(name)
    runs = [
        {
            "label": f"Run {number}",
            "temperature": temperature or puzzle.get("temperature", 298.15),
            "conditions": mix(puzzle, amounts),
        }
        for number, amounts in enumerate(mixes, start=1)
    ]
    reactions = reactions or reactions_from_coefficients(puzzle)
    result = simulate(request(puzzle, reactions, runs), puzzle, 200)
    json.dumps(result, allow_nan=False)
    return result


@pytest.mark.parametrize(
    ("name", "mixes", "temperature"),
    [
        # Radicals in the mix are gone within microseconds, between two of the
        # evenly spaced time points that the fit used to integrate over.
        pytest.param("Bromine", [{"H2": 1, "Br2": 1, "Br": 1}], None, id="Br"),
        pytest.param("Bromine", [{"H2": 0.5, "Br2": 1, "H": 0.1}], None, id="H"),
        pytest.param("Ethane", [{"C2H6": 2, "CH3": 2}], None, id="CH3"),
        pytest.param("Ethane", [{"C2H6": 2, "C2H5": 0.5}], None, id="C2H5"),
        # Bromine is missing from both mixes, but the solver's traces of it, at
        # 1e-50 bar, passed for evidence.
        pytest.param("Bromine", [{"H2": 1}, {"H": 1}], None, id="no-bromine"),
        pytest.param("Bromine", [{"H2": 1}], None, id="hydrogen-alone"),
        # Steps that run in neither mix got negative rate constants.
        pytest.param(
            "Chlorine", [{"Cl3CH": 1}, {"Cl3CH": 1, "Cl3C": 1}], None, id="Cl3C"
        ),
        # Too cold to settle in time, so no plateau to read the K of each step from.
        pytest.param("Chlorine", [{"Cl2": 0.5, "CH4": 2}], 240.0, id="cold"),
        # Cl3CH is made last, after the time the fit used to stop looking.
        pytest.param("Chlorine", [{"ClCH3": 1}], None, id="late"),
        pytest.param("NO and Br2 to NOBr", [{"NO": 0.1, "Br2": 0.5}], None, id="thin"),
    ],
)
def test_the_right_answer_solves(name, mixes, temperature):
    assert score(name, mixes, temperature)["score"] > 97.0


def test_a_harmless_extra_step_does_not_break_the_right_answer():
    reactions = reactions_from_coefficients(load_puzzle("Chlorine"))
    extra = ["Cl2", "CH3", "HCl", "ClCH2"]
    result = score("Chlorine", [{"Cl2": 1, "CH4": 1}], reactions=[*reactions, extra])
    assert result["user"] is not None
    assert result["score"] > 97.0


def test_a_mechanism_that_does_nothing_is_scored_on_the_whole_run():
    # H2 = 2 H barely runs, so its curves settle at once. The first moments, when
    # H2 and Br2 are still there, used to be all that was compared: 35%.
    result = score("Bromine", [{"H2": 1, "Br2": 1}], reactions=[["H2", "", "H", "H"]])
    assert result["time"][-1] > 200.0
    assert result["score"] < 1.0


def test_species_match_holds_a_settled_run_at_its_last_values():
    true = np.array([[0.0, 1.0, 2.0, 3.0], [0.0, 1.0, 1.0, 1.0]])
    settled = np.array([[0.0, 1.0], [0.0, 1.0]])
    stuck = np.array([[0.0, 1.0], [0.0, 0.0]])
    assert species_match(true, settled) == [100.0]
    assert species_match(true, stuck) == [0.0]


def test_species_match_weighs_time_not_points():
    # Three of the four points are in the first tenth of the run.
    time = [0.0, 0.05, 0.1, 1.1]
    true = np.array([time, [1.0, 1.0, 1.0, 1.0]])
    user = np.array([time, [0.0, 0.0, 1.0, 1.0]])
    assert species_match(true, user)[0] == pytest.approx(100 * (1 - 0.075 / 1.1))


def test_a_quiet_start_is_not_taken_for_the_end():
    puzzle = load_puzzle("NO2 to N2O4")
    from game.simulate import make_solution

    mechanism = make_solution(
        {"jobID": "quiet", "reactions": reactions_from_coefficients(puzzle)}, puzzle
    )
    time = np.linspace(0.0, 100.0, 1001)
    # Nothing until 40, then a change until 60.
    curve = np.clip((time - 40.0) / 20.0, 0.0, 1.0)
    run = Experiment(
        mechanism, 300.0, time, np.column_stack([1.0 - curve, curve / 2.0])
    )
    run.find_flat_region("quiet")
    assert 59.0 < run.time_array[-1] < 75.0

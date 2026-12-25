"""Run every shipped puzzle through the real simulation path.

The unit tests use tiny hand-made mechanisms, so they can pass while the real
puzzles fail (for example after a NumPy or SciPy upgrade). These tests
feed each puzzle its own answer and a partial answer, and check the score.
"""

import json
from pathlib import Path

import pytest

from game.simulate import simulate

PUZZLES_DIR = Path(__file__).resolve().parent.parent / "puzzles"
PUZZLE_NAMES = sorted(p.stem for p in PUZZLES_DIR.glob("*.json"))


def load_puzzle(name: str) -> dict:
    return json.loads((PUZZLES_DIR / f"{name}.json").read_text())


# A one-step puzzle (the tutorial) has no partial answer.
MULTI_STEP_PUZZLE_NAMES = [
    name for name in PUZZLE_NAMES if len(load_puzzle(name)["coefficient_array"]) > 1
]


def reactions_from_coefficients(puzzle: dict) -> list[list[str]]:
    """Turn the puzzle's coefficient array back into [R1, R2, P1, P2] slots,
    the shape the play page sends."""
    species = sorted(puzzle["coefficient_dict"], key=puzzle["coefficient_dict"].get)
    reactions = []
    for row in puzzle["coefficient_array"]:
        reactants, products = [], []
        for name, coefficient in zip(species, row):
            if coefficient < 0:
                reactants += [name] * int(-coefficient)
            elif coefficient > 0:
                products += [name] * int(coefficient)
        reactions.append((reactants + ["", ""])[:2] + (products + ["", ""])[:2])
    return reactions


def run(puzzle_name: str, reactions: list[list[str]]):
    puzzle = load_puzzle(puzzle_name)
    data = {
        "jobID": f"test-{puzzle_name}",
        "reactions": reactions,
        "temperature": puzzle.get("temperature", 298.15),
        "conditions": [
            {"name": reagent, "amount": 1.0, "temperature": 298.15}
            for reagent in puzzle["reagentPERs"]
        ],
    }
    return simulate(data, puzzle)


def test_puzzles_are_found():
    assert len(PUZZLE_NAMES) >= 5


@pytest.mark.parametrize("puzzle_name", PUZZLE_NAMES)
def test_exact_answer_scores_near_100(puzzle_name):
    reactions = reactions_from_coefficients(load_puzzle(puzzle_name))
    result = run(puzzle_name, reactions)
    # Not quite 100 with published kinetics: a falloff rate changes with the
    # total pressure, which the player's mass-action model cannot follow. Still
    # well above the pass mark of 95.
    assert result["score"] > 97.0
    assert result["user"] is not None


@pytest.mark.parametrize("puzzle_name", PUZZLE_NAMES)
def test_every_species_shows_up(puzzle_name):
    # Chlorine once promised CCl4 but had no step that made CCl3, so neither ever
    # formed, and no run of the starting species could show the last step.
    puzzle = load_puzzle(puzzle_name)
    result = run(puzzle_name, reactions_from_coefficients(puzzle))
    # With published kinetics, radicals are real at far smaller amounts.
    smallest = 1e-20 if "kinetics" in puzzle else 1e-3
    peaks = dict(zip(result["species"], map(max, result["true"]), strict=True))
    assert {name for name, peak in peaks.items() if peak < smallest} == set()


@pytest.mark.parametrize("puzzle_name", MULTI_STEP_PUZZLE_NAMES)
def test_partial_answer_scores_lower(puzzle_name):
    reactions = reactions_from_coefficients(load_puzzle(puzzle_name))
    score = run(puzzle_name, reactions[:1])["score"]
    assert 0.0 <= score < 90.0


def test_one_step_bromine_answer_scores_lower_than_the_chain():
    # With published kinetics the radicals count in the score, so the textbook
    # "wrong answer" H2 + Br2 -> 2 HBr no longer scores near 100.
    chain = run("Bromine", reactions_from_coefficients(load_puzzle("Bromine")))
    one_step = run("Bromine", [["H2", "Br2", "HBr", "HBr"]])
    assert chain["score"] > 99.0
    assert one_step["score"] < 70.0


def test_ethane_without_its_second_termination_falls_short():
    # Leaving out C2H5 + H -> C2H6 once scored nearly as well as the full chain,
    # because the rate fit's passes swung between two fits and stopped on the
    # worse one.
    reactions = reactions_from_coefficients(load_puzzle("Ethane"))
    missing = [r for r in reactions if r != ["C2H5", "H", "C2H6", ""]]
    assert len(missing) == len(reactions) - 1
    assert run("Ethane", missing)["score"] < 50.0

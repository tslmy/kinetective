"""The lamp: light-driven steps in a puzzle with published kinetics."""

import json
from pathlib import Path

import numpy as np
import pytest

from game.simulate import experiment, simulate
from kernel.data.kinetics import Kinetics, Light

BROMINE = json.loads(Path("puzzles/Bromine.json").read_text())
SPECIES = sorted(BROMINE["coefficient_dict"], key=BROMINE["coefficient_dict"].get)
MIX = [
    {"name": "Br2", "amount": 1, "temperature": 300},
    {"name": "H2", "amount": 1, "temperature": 300},
]
# The true mechanism, as the play page sends it.
ANSWER = [
    ["Br2", "", "Br", "Br"],
    ["Br", "H2", "HBr", "H"],
    ["H", "Br2", "HBr", "Br"],
    ["HBr", "", "Br", "H"],
    ["H2", "", "H", "H"],
]


def half_time(result: dict, species: str = "Br2") -> float:
    """Seconds until half of the species' change is done."""
    curve = np.array(result["true"][result["species"].index(species)])
    change = np.abs(curve - curve[0])
    return result["time"][int(np.argmax(change >= 0.5 * change[-1]))]


def test_light_splits_one_way_at_its_rate():
    light = Light.from_list(
        [{"splits": "Br2", "into": ["Br", "Br"], "rate": 0.1}], SPECIES
    )
    conc = np.zeros(len(SPECIES))
    conc[SPECIES.index("Br2")] = 2.0
    change = light.rate_of_change(conc, time_unit=10.0)
    assert change[SPECIES.index("Br2")] == pytest.approx(-2.0)
    assert change[SPECIES.index("Br")] == pytest.approx(4.0)


def test_a_player_step_is_lit_only_if_it_is_the_light_driven_step():
    light = Light.from_list(
        [{"splits": "Br2", "into": ["Br", "Br"], "rate": 0.1}], SPECIES
    )
    true_rows = np.array(BROMINE["coefficient_array"])
    # Written either way round, the Br2 split matches; the chain steps do not.
    assert light.matching(true_rows[:1]) is not None
    assert light.matching(-true_rows[:1]) is not None
    assert light.matching(true_rows[1:3]) is None


def test_the_lamp_is_out_unless_the_request_says_lit():
    block = BROMINE["kinetics"]
    assert Kinetics.from_dict(block, SPECIES).light is None
    assert Kinetics.from_dict(block, SPECIES, lamp_lit=True).light is not None
    # A reagent's canister stays dark.
    lit = Kinetics.from_dict(block, SPECIES, lamp_lit=True)
    assert lit.subset([0], ["Br2", "Br"]).light is None


def test_a_lit_lamp_speeds_up_bromine():
    def run(temperature: float, lamp: bool) -> dict:
        request = {"jobID": "lamp", "temperature": temperature, "conditions": MIX}
        return experiment({**request, "lamp": lamp}, BROMINE)

    dark, lit = run(500.0, False), run(500.0, True)
    # In the dark at 500 K half of it takes days; lit, minutes.
    assert half_time(dark) > 86400
    assert half_time(lit) < 600


@pytest.mark.parametrize("lamp", [False, True])
def test_the_true_answer_still_solves_bromine(lamp):
    request = {
        "jobID": "lamp",
        "temperature": 600.0,
        "conditions": MIX,
        "reactions": ANSWER,
        "lamp": lamp,
    }
    assert simulate(request, BROMINE)["score"] > 99.5


def test_a_lit_run_and_a_dark_run_are_scored_together_each_with_its_own_lamp():
    # The same mix at 500 K: dark, the chain barely starts; lit, it runs in
    # minutes. One set of rate constants must explain both.
    runs = [
        {"label": "Dark", "temperature": 500.0, "conditions": MIX, "lamp": False},
        {"label": "Lit", "temperature": 500.0, "conditions": MIX, "lamp": True},
    ]
    request = {
        "jobID": "lamp",
        "temperature": 500.0,
        "conditions": MIX,
        "reactions": ANSWER,
        "lamp": False,
        "runs": runs,
    }
    result = simulate(request, BROMINE)
    dark, lit = ({**run, "species": result["species"]} for run in result["runs"])
    assert half_time(lit) < 600
    assert half_time(dark) > 86400
    # Alone, each scores near 100; together the fit is a compromise, because the
    # dark run barely pins down the radical steps.
    assert dark["score"] > 95.0 and lit["score"] > 95.0

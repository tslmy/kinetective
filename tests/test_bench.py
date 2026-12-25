"""The experiment bench: runs of the true mechanism with any species, no score."""

import json
from pathlib import Path

import numpy as np
import pytest

from game.browser import run_experiment
from game.simulate import experiment, prepare_experiment, sample_indices


def bromine() -> dict:
    return json.loads(Path("puzzles/Bromine.json").read_text())


def request(conditions: list[dict], temperature: float = 600.0) -> dict:
    return {"jobID": "test-bench", "temperature": temperature, "conditions": conditions}


def reagents(amount: float = 1.0) -> list[dict]:
    return [
        {"name": "Br2", "amount": amount, "temperature": 298.15},
        {"name": "H2", "amount": amount, "temperature": 298.15},
    ]


def test_a_species_that_is_not_a_reagent_is_added_to_the_mix():
    conditions = reagents() + [{"name": "HBr", "amount": 0.5}]
    _, condition, _ = prepare_experiment(request(conditions), bromine(), 600.0)
    assert condition.reagent_concentrations == {"Br2": 1.0, "H2": 1.0}
    assert condition.added_concentrations == {"HBr": 0.5}


def test_a_reagent_left_out_goes_in_at_zero():
    conditions = [{"name": "Br2", "amount": 1.0, "temperature": 298.15}]
    _, condition, _ = prepare_experiment(request(conditions), bromine(), 600.0)
    assert condition.reagent_concentrations == {"Br2": 1.0, "H2": 0.0}
    assert condition.added_concentrations == {}


def test_an_unknown_species_is_refused():
    with pytest.raises(ValueError, match="no species called Cl2"):
        prepare_experiment(
            request(reagents() + [{"name": "Cl2", "amount": 1.0}]), bromine(), 600.0
        )


def test_experiment_returns_true_curves_in_seconds_and_no_score():
    result = experiment(request(reagents()), bromine(), max_points=200)
    assert result["species"] == ["Br2", "Br", "HBr", "H2", "H"]
    assert result["time_unit"] == "s"
    assert set(result) == {"species", "time", "time_unit", "true"}
    n = len(result["time"])
    assert all(len(row) == n for row in result["true"])
    assert np.all(np.diff(result["time"]) > 0)
    # Br2 and H2 turn into HBr.
    hbr = result["species"].index("HBr")
    assert result["true"][hbr][0] == pytest.approx(0.0, abs=1e-6)
    assert result["true"][hbr][-1] > 1.0
    json.dumps(result)


def test_a_species_that_is_not_a_reagent_goes_straight_into_the_mix():
    conditions = reagents() + [{"name": "HBr", "amount": 0.5}]
    result = experiment(request(conditions), bromine(), max_points=200)
    hbr = result["species"].index("HBr")
    assert result["true"][hbr][0] == pytest.approx(0.5)


def test_hbr_at_the_start_slows_the_reaction():
    # The product slows its own formation: the inhibition Bodenstein measured.
    def half_time(conditions):
        result = experiment(request(conditions), bromine(), max_points=2000)
        h2 = np.array(result["true"][result["species"].index("H2")])
        return np.interp(0.5, (h2[0] - h2) / (h2[0] - h2[-1]), result["time"])

    plain = half_time(reagents())
    inhibited = half_time(reagents() + [{"name": "HBr", "amount": 2.0}])
    assert inhibited > 1.2 * plain


def test_runs_at_different_temperatures_share_seconds():
    warm = experiment(request(reagents(), 600.0), bromine(), max_points=200)
    hot = experiment(request(reagents(), 700.0), bromine(), max_points=200)
    # Each run's span follows its own speed, in real seconds.
    assert hot["time"][-1] < warm["time"][-1] / 10


def test_run_experiment_returns_json_and_streams_the_log():
    lines: list[str] = []
    conditions = reagents() + [{"name": "HBr", "amount": 0.5}]
    result = json.loads(
        run_experiment(
            json.dumps(request(conditions)), json.dumps(bromine()), lines.append
        )
    )
    assert "score" not in result
    assert any("Adding 0.5 of HBr" in line for line in lines)
    assert any("Pre-equilibrat" in line for line in lines)


def test_sample_indices_keep_both_ends_and_the_first_moments():
    time = np.linspace(0.0, 100.0, 100_000)
    run = np.array([time, np.exp(-time)])
    indices = sample_indices(run, 200)
    assert indices[0] == 0 and indices[-1] == 99_999
    assert len(indices) <= 202
    assert np.all(np.diff(indices) > 0)
    # Log-spaced picks put several points in the first thousandth of the run.
    assert np.sum(time[indices] < 0.1) >= 20
    np.testing.assert_array_equal(sample_indices(run[:, :50], 200), np.arange(50))


def test_sample_indices_skip_the_time_before_anything_moves():
    # The engine's points reach far closer to 0 than a log axis should.
    time = np.concatenate([[0.0], np.geomspace(1e-12, 100.0, 10_000)])
    slow = sample_indices(np.array([time, np.exp(-time)]), 200)
    assert slow[0] == 0
    assert time[slow[1]] == pytest.approx(1e-3, rel=0.01)
    # A mix that changes at once is shown from its first change on.
    fast = sample_indices(np.array([time, np.exp(-1e6 * time)]), 200)
    assert 1e-10 < time[fast[1]] < 1e-8

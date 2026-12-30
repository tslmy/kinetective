import logging
from dataclasses import dataclass

import numpy as np
from numpy._typing import NDArray
from tabulate import tabulate

from kernel.data import (
    condition_class,
    kinetics,
    puzzle_class,
    reaction_mechanism_class,
    solution_class,
)
from kernel.engine import align
from kernel.engine.driver import run_proposed_experiments, run_true_experiment


def species_match(true_data: np.ndarray, user_data: np.ndarray) -> list[float | None]:
    """
    Return how closely the player's curve follows the true one, per species, in percent.

    For each species the error is the area between the curves over the area under
    the true one, capped at 1, and the match is 100 * (1 - error). Both runs count
    in full: one that settled earlier stays at its last values. A species whose
    true curve is zero throughout has no match (None).
    """
    true_aligned, user_aligned = align.make_same_length(true_data, user_data)
    # Areas, not sums over the points, since the points crowd at the start.
    time = true_aligned[0]
    diff = np.trapezoid(np.abs(true_aligned[1:] - user_aligned[1:]), time, axis=1)
    totals = np.trapezoid(np.abs(true_aligned[1:]), time, axis=1)
    return [
        float(1.0 - min(d / t, 1.0)) * 100 if t > 0 else None
        for d, t in zip(diff, totals, strict=True)
    ]


def score_user_answer(true_data: np.ndarray, user_data: np.ndarray) -> float:
    """
    Compare user_data to true_data and return a score as a percentage (100 = perfect match).

    The score is the mean of species_match over the species that are present.
    Every species counts the same, so a radical at a millionth of the reagents'
    concentration counts as much as they do.
    """
    matches = [m for m in species_match(true_data, user_data) if m is not None]
    return float(np.mean(matches)) if matches else 0.0


def read_number(value: object, what: str) -> float:
    """
    Return `value` as a finite, non-negative float, or raise a ValueError naming `what`.

    The page sends `null` for a number field it could not read (blank, or text such
    as "1e"); without this check the engine fails deep inside odeint with an
    object-dtype error.
    """
    if isinstance(value, bool):
        number = None
    else:
        try:
            number = float(value)  # type: ignore[arg-type]
        except (TypeError, ValueError):
            number = None
    if number is None or not np.isfinite(number) or number < 0:
        raise ValueError(f"{what} must be a number of 0 or more, not {value!r}.")
    return number


def prepare_experiment(
    data: dict, puzzle_definition: dict, temperature: float
) -> tuple[puzzle_class.puzzle, condition_class.Condition, kinetics.Kinetics | None]:
    """
    Build the puzzle and the condition of one experiment from a page request.

    Each entry of data["conditions"] is {name, amount, temperature} for one species
    the player puts in. A puzzle reagent first sits in a canister of its own at its
    own temperature, where it may partly react with itself; any other species is
    poured straight into the mix. A reagent left out goes in at 0.
    """
    logger = logging.getLogger(data["jobID"]).getChild("run_experiments")
    temperature = read_number(temperature, "The reaction temperature")
    # Now start preparing the instances of custom classes for further actual use in Engine.Driver:
    #    (1) Instance of the Puzzle class:
    #           (1.1) general data:
    elementary_reactions = np.array(puzzle_definition["coefficient_array"], dtype=float)
    # `coefficient_dict` maps species names to their indices in the coefficient array.
    species_list = species_in_order(puzzle_definition)
    num_rxn = len(puzzle_definition["coefficient_array"])
    num_mol = len(species_list)
    logger.info(
        "        %i species are involved. They are: %s", num_mol, " ".join(species_list)
    )
    # Published rate parameters, if the puzzle has them.
    puzzle_kinetics = (
        kinetics.Kinetics.from_dict(
            puzzle_definition["kinetics"],
            species_list,
            lamp_lit=bool(data.get("lamp", False)),
        )
        if "kinetics" in puzzle_definition
        else None
    )
    #           (1.2) data about the reagents, used in pre-equilibrium computations:
    #         - - - - - - - - - - - - - - -
    logger.info("    (0) Pre-equilibration data:")
    this_puzzle = puzzle_class.puzzle(
        num_rxn,
        num_mol,
        species_list,
        elementary_reactions,
        puzzle_definition["energy_dict"],
        reagent_dictionary=[
            # Note: We use a list here because we want to keep the order of the reagents as they are defined in the puzzle file.
            # TODO: Why would it matter? The `.json` files, when loaded into the Python realm as `dict`s, will not be ordered.
            (
                reagent,
                make_reaction_mechanism_for_reagent(
                    PERsToggles,
                    data["jobID"],
                    puzzle_definition,
                    reagent,
                    species_list,
                    puzzle_kinetics,
                ),
            )
            for reagent, PERsToggles in puzzle_definition["reagentPERs"].items()
        ],
        Ea=puzzle_definition.get("transition_state_energies", None),
        kinetics=puzzle_kinetics,
    )
    logger.info("    (1) Puzzle Instance successfully created.")
    #    (2) Instance of the Condition class:
    by_name = {entry["name"]: entry for entry in data["conditions"]}
    unknown = [name for name in by_name if name not in species_list]
    if unknown:
        raise ValueError(f"This puzzle has no species called {', '.join(unknown)}.")
    r_names = list(puzzle_definition["reagentPERs"])
    r_concs = [
        read_number(by_name[name]["amount"], f"The amount of {name}")
        if name in by_name
        else 0.0
        for name in r_names
    ]
    r_temps = [
        read_number(by_name[name]["temperature"], f"The temperature of {name}")
        if name in by_name
        else temperature
        for name in r_names
    ]
    added = {
        name: read_number(entry["amount"], f"The amount of {name}")
        for name, entry in by_name.items()
        if name not in r_names
    }
    m_concs = [0.0] * num_mol
    logger.info(
        "        %i reagents and %i other species out of %i species.",
        len(r_names),
        sum(1 for amount in added.values() if amount > 0),
        num_mol,
    )
    #         - - - - - - - - - - - - - - -
    this_condition: condition_class.Condition = condition_class.Condition(
        temperature,
        species_list,
        r_names,
        r_temps,
        r_concs,
        m_concs,
        added_concentrations={name: a for name, a in added.items() if a > 0},
    )
    logger.info("    (2) Condition Instance successfully created.")
    return this_puzzle, this_condition, puzzle_kinetics


def species_in_order(puzzle_definition: dict) -> list[str]:
    """The puzzle's species, in the order of their index in the coefficient array."""
    return sorted(
        puzzle_definition["coefficient_dict"],
        key=puzzle_definition["coefficient_dict"].get,
    )


def make_solution(data: dict, puzzle_definition: dict) -> solution_class.solution:
    """Build the player's proposed mechanism from the reactions on the page."""
    logger = logging.getLogger(data["jobID"]).getChild("run_experiments")
    species_list = species_in_order(puzzle_definition)
    num_mol = len(species_list)
    coefficient_array_proposed = []
    for each_rxn_proposed in data["reactions"]:
        coefficient_line_proposed = [0] * num_mol
        for slot_id, each_slot in enumerate(each_rxn_proposed):
            if each_slot == "":
                continue
            if each_slot not in species_list:
                logger.error(
                    '            The species "%s" is not in the list of species: %s',
                    each_slot,
                    ", ".join(species_list),
                )
                continue
            species_id = species_list.index(each_slot)
            # Reactants (which sit in the first 2 slots) have a positive coefficient, because they are consumed in the reaction.
            # Products (which sit in the last 2 slots) have a negative coefficient, because they are produced in the reaction.
            coefficient_line_proposed[species_id] += 1 if slot_id < 2 else -1
        coefficient_array_proposed.append(coefficient_line_proposed)
    # collect the equilibrated concentrations
    table = tabulate(
        coefficient_array_proposed,
        headers=species_list,
        floatfmt=".4g",
        tablefmt="github",
    )
    num_rxn_proposed = len(coefficient_array_proposed)
    logger.info(
        f"        User-proposed {num_rxn_proposed} reactions. They form a coefficient array of:\n%s",
        table,
    )
    table = tabulate(
        puzzle_definition["coefficient_array"],
        headers=species_list,
        floatfmt=".4g",
        tablefmt="github",
    )
    logger.info(
        "        Compare this array with the true coefficient array:\n%s",
        table,
    )
    #         - - - - - - - - - - - - - - -
    this_solution = solution_class.solution(
        num_rxn_proposed,
        num_mol,
        species_list,
        coefficient_array_proposed,
        puzzle_definition["energy_dict"],
    )
    logger.info("    (3) Solution Instance successfully created.")
    return this_solution


@dataclass
class RunOutcome:
    """One run scored: the true curves, the player's (None if their model failed)."""

    true_data: np.ndarray
    user_data: np.ndarray | None
    score: float
    # How many seconds one time unit stands for; None without published kinetics.
    seconds_per_time_unit: float | None


def run_experiments_together(
    data: dict, puzzle_definition: dict, runs: list[dict], diag: bool = False
) -> list[RunOutcome]:
    """
    Run the true mechanism in every run, then fit the player's mechanism to all
    of them at once and score it on each.

    Each run is {temperature, conditions, lamp}, as a plot request has them. Rate
    constants depend on the temperature only, so the runs at one temperature share
    one set of fitted rate constants: a mechanism that only explains one starting
    mix scores badly on the others.
    """
    logger = logging.getLogger(data["jobID"]).getChild("run_experiments")
    this_solution = make_solution(data, puzzle_definition)
    conditions, true_runs, units, run_kinetics = [], [], [], []
    puzzle_kinetics = None
    for number, run in enumerate(runs, start=1):
        if len(runs) > 1:
            logger.info("    Run %i of %i:", number, len(runs))
        this_puzzle, this_condition, puzzle_kinetics = prepare_experiment(
            # Each run keeps its own lamp; a run that doesn't say uses the page's.
            {
                **data,
                "conditions": run["conditions"],
                "lamp": run.get("lamp", data.get("lamp", False)),
            },
            puzzle_definition,
            run["temperature"],
        )
        logger.info("    (4) Simulating...")
        logger.info("         (a) True Model first:")
        logger.info("             simulating...")
        report: dict = {}
        true_runs.append(
            run_true_experiment(
                data["jobID"], this_puzzle, this_condition, diag=diag, report=report
            )
        )
        conditions.append(this_condition)
        units.append(report.get("seconds_per_time_unit"))
        run_kinetics.append(puzzle_kinetics)

    user_runs: list[np.ndarray | None] = [None] * len(runs)
    by_temperature: dict[float, list[int]] = {}
    for index, condition in enumerate(conditions):
        by_temperature.setdefault(condition.reaction_temperature, []).append(index)
    for temperature, indices in by_temperature.items():
        logger.info("         (b) User Model then, at %g K:", temperature)
        logger.info("             simulating...")
        fitted = run_proposed_experiments(
            data["jobID"],
            [conditions[i] for i in indices],
            this_solution,
            [true_runs[i] for i in indices],
            diag=diag,
            kinetics=puzzle_kinetics,
            seconds_per_time_unit=[units[i] for i in indices],
            puzzle_coefficient_array=np.array(
                puzzle_definition["coefficient_array"], dtype=float
            ),
            run_kinetics=[run_kinetics[i] for i in indices],
        )
        for i, user_data in zip(indices, fitted, strict=True):
            user_runs[i] = user_data

    return [
        RunOutcome(
            true_data,
            user_data,
            score_user_answer(true_data, user_data) if user_data is not None else 0.0,
            unit,
        )
        for true_data, user_data, unit in zip(true_runs, user_runs, units, strict=True)
    ]


def run_experiments(
    data: dict,
    puzzle_definition: dict,
    temperature: float,
    diag: bool = False,
    report: dict | None = None,
) -> tuple[np.ndarray, np.ndarray | None, float]:
    """
    Run the true mechanism and the player's proposed mechanism.

    Returns the true data, the player's data (None if their model failed) and the
    score. Each data array has time in row 0 and one row per species after it.
    If `report` is a dict, it receives "seconds_per_time_unit" (None unless the
    puzzle has published kinetics).
    """
    (outcome,) = run_experiments_together(
        data,
        puzzle_definition,
        [{"temperature": temperature, "conditions": data["conditions"]}],
        diag=diag,
    )
    if report is not None:
        report["seconds_per_time_unit"] = outcome.seconds_per_time_unit
    return outcome.true_data, outcome.user_data, outcome.score


def drawable(outcome: RunOutcome, max_points: int) -> dict:
    """One scored run as plain data that a browser can draw (see simulate())."""
    true_data, user_data = outcome.true_data, outcome.user_data
    matches = species_match(true_data, user_data) if user_data is not None else None
    if user_data is not None:
        true_data, user_data = align.make_same_length(true_data, user_data)
    kept = sample_indices(true_data, max_points)
    true_sampled = true_data[:, kept]
    unit = outcome.seconds_per_time_unit
    return {
        # In seconds for a puzzle with published kinetics, else in time units.
        "time": (true_sampled[0] * (unit or 1.0)).tolist(),
        "time_unit": "s" if unit else None,
        "true": true_sampled[1:].tolist(),
        "user": user_data[1:, kept].tolist() if user_data is not None else None,
        "score": float(outcome.score),
        # Per species, in the order of "species"; None where the true curve is zero.
        "species_scores": matches,
    }


def simulate(
    data: dict,
    puzzle_definition: dict,
    max_points: int = 1000,
) -> dict:
    """
    Run a plot request and return plain data that a browser can draw.

    `data` is the request the play page builds (jobID, reactions, temperature,
    conditions, lamp). It may also hold "runs", a list of {label, temperature,
    conditions, lamp}: then the player's mechanism is fitted to all of them at once and
    scored on each, instead of on the one mix of temperature and conditions.

    The result holds the species names in index order and "runs": per run, its
    label, the time axis (in seconds when `time_unit` is "s"), the true and the
    player's concentrations per species (the player's are None if their model
    failed), the score in percent and each species' match in percent. "score" is
    the mean of the runs' scores. The worst run's time, time_unit, true, user and
    species_scores are also given at the top level.
    """
    runs = data.get("runs") or [
        {
            "label": None,
            "temperature": data["temperature"],
            "conditions": data["conditions"],
        }
    ]
    outcomes = run_experiments_together(data, puzzle_definition, runs)
    drawn = [
        {"label": run.get("label"), **drawable(outcome, max_points)}
        for run, outcome in zip(runs, outcomes, strict=True)
    ]
    worst = min(drawn, key=lambda run: run["score"])
    return {
        "species": species_in_order(puzzle_definition),
        **{key: value for key, value in worst.items() if key != "label"},
        "score": float(np.mean([run["score"] for run in drawn])),
        "runs": drawn,
    }


def sample_indices(true_data: np.ndarray, max_points: int) -> np.ndarray:
    """
    Pick at most about `max_points` of a run's time points, keeping both ends.

    Half are evenly spaced in time and half in log time, so a chart with a log
    time axis still sees the first moments of the run. The log half starts at a
    hundred-thousandth of the run, or earlier if the mix has already changed by
    then: the engine's own points reach far closer to 0.
    """
    time = true_data[0]
    length = time.size
    if length <= max_points:
        return np.arange(length)
    moved = np.abs(true_data[1:] - true_data[1:, :1]).max(axis=0)
    changed = int(np.argmax(moved > 0.001 * moved.max()))
    first = min(time[max(changed, 1)], time[-1] * 1.0e-5)
    half = max(2, max_points // 2)
    wanted = np.concatenate(
        [np.linspace(time[0], time[-1], half), np.geomspace(first, time[-1], half)]
    )
    kept = np.searchsorted(time, wanted).clip(0, length - 1)
    return np.unique(np.concatenate([[0], kept, [length - 1]]))


def experiment(data: dict, puzzle_definition: dict, max_points: int = 1000) -> dict:
    """
    Run one bench experiment: the true mechanism only, with no score.

    `data` has jobID, temperature and conditions, as for simulate(). The result
    holds the species names in index order, the time axis (in seconds when
    `time_unit` is "s", so runs at different temperatures can share one axis) and
    the true concentrations per species.
    """
    this_puzzle, this_condition, _ = prepare_experiment(
        data, puzzle_definition, data["temperature"]
    )
    report: dict = {}
    true_data = run_true_experiment(
        data["jobID"], this_puzzle, this_condition, report=report
    )
    seconds_per_time_unit = report.get("seconds_per_time_unit")
    sampled = true_data[:, sample_indices(true_data, max_points)]
    return {
        "species": species_in_order(puzzle_definition),
        "time": (sampled[0] * (seconds_per_time_unit or 1.0)).tolist(),
        "time_unit": "s" if seconds_per_time_unit else None,
        "true": sampled[1:].tolist(),
    }


def make_reaction_mechanism_for_reagent(
    is_each_involved: list[bool],
    job_id: str,
    puzzle_definition: dict,
    reagent: str,
    species_list: list[str],
    puzzle_kinetics: kinetics.Kinetics | None = None,
):
    """
    Make a reaction mechanism for the natural reaction of the reagent when sitting idle in a canister/beaker.
    This will be used for simulating the pre-equilibration of the reagent.
    """
    logger = logging.getLogger(job_id).getChild("make_reaction_mechanism_for_reagent")
    logger.info('        Making reaction mechanism for the reagent "%s":', reagent)
    reagent_id = puzzle_definition["coefficient_dict"][reagent]
    # Filter for pre-equilibration reactions:
    pre_equl_elem_rxns = [
        # `is_involved` = "is this elementary reaction involved in the pre-equilibration of this reagent?"
        rxn
        for rxn, is_involved in zip(
            puzzle_definition["coefficient_array"], is_each_involved
        )
        if is_involved
    ]
    rows = [i for i, is_involved in enumerate(is_each_involved) if is_involved]
    if not pre_equl_elem_rxns:
        logger.info(
            f'            For the reagent #{reagent_id} "{reagent}", no pre-equilibration is needed.'
        )
        pre_equl_elem_rxns = np.array([[0.0]], dtype=float)
        reagent_species_list = [reagent]
    else:
        # convert it into a numpy dict
        pre_equl_elem_rxns = np.array(pre_equl_elem_rxns, dtype=float)
        # a boolean array of whether each species specified in the puzzle file is present in this set of ElemRxns for preEqul.
        if_uninvolvedSpecies: NDArray[np.bool_] = np.all(
            pre_equl_elem_rxns == False, axis=0
        )
        # now, remove unused species to simplify the rxn. set used for pre-equilibration of this particular reagent:
        pre_equl_elem_rxns = np.delete(
            pre_equl_elem_rxns, np.where(if_uninvolvedSpecies), axis=1
        )
        logger.debug(f"            species_list         : {species_list}")
        logger.debug(f"            if_uninvolvedSpecies: {if_uninvolvedSpecies}")
        # List of species involved in the pre-equilibration of this reagent.
        reagent_species_list = [
            s
            for s, uninvolved in zip(species_list, if_uninvolvedSpecies)
            if not uninvolved
        ]
        # Print out the pre-equilibration reactions:
        table = tabulate(
            pre_equl_elem_rxns,
            headers=reagent_species_list,
            floatfmt=".4g",
            tablefmt="github",
        )
        logger.info("            About pre-equilibration:\n%s", table)
    reaction_mechanism = reaction_mechanism_class.reaction_mechanism(
        len(pre_equl_elem_rxns),
        len(reagent_species_list),
        reagent_species_list,
        pre_equl_elem_rxns,
        puzzle_definition["energy_dict"],
        kinetics=(
            puzzle_kinetics.subset(rows, reagent_species_list)
            if puzzle_kinetics is not None and rows
            else None
        ),
    )
    return reaction_mechanism

# Kinetective puzzles

Each `*.json` file is one puzzle, and its file name is the puzzle's name. The fields:

- `coefficient_dict`: each species and its column in `coefficient_array`.
- `coefficient_array`: one row per elementary reaction; reactants count +1 and products −1 (2 for a species that appears twice).
- `energy_dict`: each species' energy (see below).
- `reagents` and `reagentPERs`: the species a player can start with, and for each, which reactions run while it sits on its own (pre-equilibration), one boolean per reaction.
- `transition_state_energies` (optional): `"low"`, `"medium"` or `"high"` per reaction.
- `kinetics` (optional): published rate constants and thermochemistry for the true mechanism (see below).
- `temperature` (optional): the reaction temperature, in kelvin, that the play page starts at.
- `difficulty`: `"Tutorial"`, `"Starter"`, `"Medium"` or `"Hard"`. The puzzle list is sorted by it, then by name.
- `par`: how many plots (Plot presses that show something new) should be enough to crack the puzzle. Plotting no more than this earns the "within par" star; experiments are free. It is the largest number with which fewer than half of simulated players earn the star when they make only the plain run and guess from the report, and never below 2. Players who make a few more runs first mostly earn it. Real players should correct it.
- `title`: the puzzle's name as players see it, such as `"The making of nitrosyl bromide"`. The file name stays the puzzle's id in links and saved progress.
- `overall`: the overall reaction the mechanism explains, as players see it, such as `"2 NO + Br2 → 2 NOBr"`.

To publish a puzzle, add its file here in a pull request.

## Published kinetics

A puzzle with a `kinetics` block simulates its true mechanism with real rate
constants instead of the rescaled energies below. The format, with Cantera's
field names, is documented in `kernel/data/kinetics.py`; `Bromine.json` is the
example. In short:

- `thermo`: each species' `h0` (ΔfH°, J/mol) and `s0` (S°, J/(mol·K)) at 298.15 K,
  or a Cantera `NASA7` entry copied from the mechanism's own thermo data. Prefer
  NASA7 above about 500 K: constant ΔH° and ΔS° can put an equilibrium constant
  off by a factor of 2 at 900 K.
- `reactions`: for each row of `coefficient_array`, in the row's direction, a list
  of Cantera-style reactions (`rate-constant` with `A` in cm, mol, s, `b`, and `Ea`
  in J/mol; `type: three-body` with `efficiencies` where the source has them;
  `type: falloff` with `low-P-rate-constant`, `high-P-rate-constant` and `Troe`).
  List only efficiencies of the puzzle's own species.
- `light` (optional): steps the bench's gas lamp drives, such as
  `{"splits": "Br2", "into": ["Br", "Br"], "rate": 0.1}`. While the lamp is lit,
  the species splits at `rate` per second, one way only. The rate is the lamp's
  brightness, which we choose; it is not from the literature. The lamp is the
  page's light and dark theme, and each run records whether it was lit.

An amount of 1 is a partial pressure of 1 bar. Time is rescaled per experiment so
that half of the reaction is over at 10 time units; the charts show seconds. The
player's reactions get their equilibrium constants from the same thermochemistry.
A player's step that is a true step also takes on its published third bodies, and
a light-driven step the player names runs at the lamp's rate, so only one number
per step is fitted.

`tests/test_kinetics_against_cantera.py` rebuilds each such puzzle in Cantera and
checks the equilibrium constants and the true curves.

## Energies

`energy_dict` holds each species' **standard Gibbs energy of formation, gas phase, at 298.15 K, in J/mol**. Elements in their reference state (H2, O2, Cl2; Br2 is the exception, see below) are 0.

The engine rescales these energies per puzzle so that the largest energy change of any reaction is 1000·R. Only the differences between species matter, so a wrong value on one species can still distort every reaction in that puzzle.

Sources, in order of preference:

1. [NIST-JANAF Thermochemical Tables](https://janaf.nist.gov/), the ΔfG° column at 298.15 K.
2. For species JANAF does not list, the thermo libraries in [RMG-database](https://github.com/ReactionMechanismGenerator/RMG-database) (GRI-Mech 3.0, or the Chlorination library's CBS-QB3 values). Convert ΔfH° and S° at 298.15 K to ΔfG° with JANAF's element entropies: C(graphite) 5.740, H2 130.680, O2 205.152, Cl2 223.079 J/(K·mol).

Br2 is stored as the gas (3.1 kJ/mol), not the liquid reference state, because every puzzle is a gas-phase reaction.

The commit that last changed each value names its source table.

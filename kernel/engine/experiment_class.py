#
# experiment_class.py
#
"""module for the class experiment"""

import sys, logging
from typing import Optional

import numpy as np
from tabulate import tabulate

from kernel.data import kinetics as KINETICS
from kernel.data.reaction_mechanism_class import reaction_mechanism
from . import handy_functions as HANDY

# data file classes

# constants we import to help with integration
from scipy.constants import R  # 8.3144621 J / ( mol * K )
from scipy.integrate import (
    cumulative_trapezoid,
    odeint,
    solve_ivp,
)  # solve differential rate equation, we want flat concentrations at long [http://docs.scipy.org/doc/scipy/reference/integrate.html] (the doc for integrate)
from scipy.optimize import nnls

# suppress tiny numbers, numbers appear as zero if < 1E-12
np.set_printoptions(suppress=True)


class Experiment:
    """
    Represents a chemical reaction or experiment, simulating the mixing of beakers/canisters or the spontaneous
    reactions in one beaker/canister without mixing.
    """

    # ODE solver parameters
    abserr = 1.0e-8  # see documentation http://docs.scipy.org/doc/scipy/reference/generated/scipy.integrate.odeint.html
    relerr = 1.0e-6  # see documentation ^ same as above
    step_size = 300  # see documentation ^ same as above
    num_steps = 100000  # see documentation ^ same as above
    # this last parameters is class specific
    max_Keq_steps = 8  # max number of steps we take to try and find a better Keq

    # constant values
    SCALING_FACTOR = 1000.0 * R  # units are
    ENERGY_BARRIER_DICTIONARY = {"low": 1000.0, "medium": 3000.0, "high": 5000.0}
    STANDARD_TEMPERATURE = 298.15  # units are Kelvin (equivalent to 25 degrees Celsius)
    EIGENVALUE_TOLERANCE = 1e-12  # mask values lower than the tolerance when calculating the rate constants

    # choose a range of concentration values from which the (k, k-1) are calculated
    # the average slope from the START_POINT to the END_POINT is taken to be the rate constant
    RATE_CONSTANT_EXTRACTION_START_POINT = 0.0
    # Late enough for species made at the end of a chain of steps to show.
    RATE_CONSTANT_EXTRACTION_END_POINT = 60.0

    # With published kinetics, time is rescaled so that half of the reaction is
    # over after this many time units, whatever the real speed.
    KINETICS_HALF_TIME = 10.0
    # Radical concentrations can be 1e-15 of the reagents', so the solver's
    # absolute tolerance must sit far below them.
    KINETICS_ABSERR = 1.0e-30
    # A species whose peak stays below ten times the solver's absolute tolerance
    # is solver noise.
    SMALLEST_PEAK_IN_ABSERR = 10.0
    # Radicals keep the Keq of each step from settling, so the plateau search
    # would always run all max_Keq_steps windows. One window, 30 half-times,
    # shows the whole reaction.
    KINETICS_MAX_KEQ_STEPS = 1
    # Radicals poured into the mix are gone within 1e-10 of a half-time, long
    # before the first evenly spaced point, and the fit integrates over the
    # points. So this many of them crowd log-spaced towards time 0, from here.
    KINETICS_EARLY_STEPS = 4000
    KINETICS_FIRST_TIME = 1.0e-12
    # Passes of the weighted fit in fit_rate_constants_with_known_Keq.
    KNOWN_KEQ_FIT_PASSES = 6
    # A species whose peak stays below this fraction of the largest peak counts
    # as a radical in that fit.
    RADICAL_FRACTION = 1.0e-3

    reaction_profile: np.ndarray

    def __init__(
        self,
        input_reaction_mechanism: reaction_mechanism,
        input_temp: float,
        input_time: Optional[np.ndarray] = None,
        rxn_profile: Optional[np.ndarray] = None,
        Keq_threshold: Optional[float] = None,
        mass_balance_threshold: Optional[float] = None,
        stiff: Optional[bool] = None,
    ):
        # required puzzle variables
        self.species_array = input_reaction_mechanism.get_name_set()
        self.number_of_reactions = input_reaction_mechanism.number_of_reactions
        self.number_of_species = input_reaction_mechanism.number_of_species

        # the r, p, v matricess
        self.coefficient_array = input_reaction_mechanism.coefficient_array
        self.reactant_coefficient_array = (
            input_reaction_mechanism.reactant_coefficient_array
        )
        self.product_coefficient_array = (
            input_reaction_mechanism.product_coefficient_array
        )

        # as sorted single values
        # Temperatures are absolute, in kelvin, as the play page labels them.
        self.temp = float(input_temp)
        if not self.temp > 0:
            raise ValueError(f"Temperature must be above 0 K, got {input_temp!r}.")
        self.RT = R * self.temp
        self.scaling_factor = Experiment.SCALING_FACTOR
        self.Keq_threshold = (
            Keq_threshold if (Keq_threshold is not None) else pow(10, -7)
        )
        self.mass_balance_threshold = (
            mass_balance_threshold
            if (mass_balance_threshold is not None)
            else pow(10, -7)
        )

        # the Es, Ea, Er, Ep matrices
        # Size of (self.number_of_species)
        self.species_energy_array = input_reaction_mechanism.get_energy_set()

        self.activated_energy_array = input_reaction_mechanism.transition_state_energies
        # Published rate parameters, if the mechanism has them (see kernel/data/kinetics.py).
        self.kinetics: Optional[KINETICS.Kinetics] = getattr(
            input_reaction_mechanism, "kinetics", None
        )
        # Seconds per time unit; set when the published kinetics are used.
        self.time_unit: Optional[float] = None
        # Steps the lit gas lamp drives. The player's model gets these from the
        # driver, for the light-driven steps the player named.
        self.light: Optional[KINETICS.Light] = (
            self.kinetics.light if self.kinetics is not None else None
        )
        # For the player's model of a puzzle with published kinetics: how [M]
        # scales each step's rate (see KINETICS.third_body_factors), or None.
        self.rate_factors = None
        # A stiff experiment has radicals at tiny concentrations, as a puzzle with
        # published kinetics does. The player's model of such a puzzle passes
        # stiff=True, since it has no kinetics of its own.
        stiff = self.kinetics is not None if stiff is None else stiff
        self.abserr = Experiment.KINETICS_ABSERR if stiff else Experiment.abserr
        self.stiff = stiff
        self.smallest_peak = Experiment.SMALLEST_PEAK_IN_ABSERR * self.abserr
        self.max_Keq_steps = (
            Experiment.KINETICS_MAX_KEQ_STEPS if stiff else Experiment.max_Keq_steps
        )
        self.reactant_energy_array = None
        self.product_energy_array = None

        rate_constant_size_source = input_reaction_mechanism.number_of_reactions
        # the (k, k-), Rate, Keq matrices
        self.reactant_rate_constants = np.zeros(
            (rate_constant_size_source), dtype=float
        )
        self.product_rate_constants = np.zeros((rate_constant_size_source), dtype=float)
        self.reaction_rate_function = None  # np.zeros(self.number_of_reactions)
        self.theoretical_Keq_array = None  # np.zeros(self.number_of_reactions)
        self.experimental_Keq_array = None  # np.zeros(self.number_of_reactions)

        # the array of time points,
        # np.zeros(determined_at_runtime)
        self.time_array = input_time
        # the species concentration values at each time point, and the initial conc values
        # np.zeros(self.time_array.size[0], number_of_species)
        self.reaction_profile = (
            np.zeros((1, len(self.species_array)))
            if rxn_profile is None
            else rxn_profile
        )

        # logger.info("conc array ", self.reaction_profile)

        # all experiments require an array of transition state energies which is stored in self.activated_energy_array; these values are either given, in the case of a 'true model', or they are calculated, in the case of a 'proposed model'
        # from this the energies of the reactants and the products can be calculated
        # towards the goal of smoothing out plots and making calculations easier, as well as improving the user's experience
        # these calculated values are scaled, this scaling occurs below

        # first we calculate the 'unscaled' Er and Ep
        self.find_Er()
        self.find_Ep()

        # find the largest energy difference between products and reactants for all elementary reactions
        delta_energy_array = np.fabs(
            np.subtract(self.product_energy_array, self.reactant_energy_array)
        )
        # the constant SCALING_FACTOR, defined above, is normalized by the largest energy difference
        scaling_factor = np.divide(self.scaling_factor, np.amax(delta_energy_array))
        # species energies are then scaled by this factor
        self.species_energy_array = np.multiply(
            scaling_factor, self.species_energy_array
        )

        # we recalculate the Er and Ep, which depend on the self.species_energy_array, which has been scaled
        self.find_Er()
        self.find_Ep()

        #### possible diagnostic checks ####
        # make sure that none of the energies are NaN or +/- infinity
        assert np.all(np.isfinite(self.species_energy_array))

    # this method  is invoked when str() is called on an experiment_class object
    def __str__(self):
        user_ouput = "This is an instance of an experiment class object"
        return user_ouput

    # returns an array of the difference between products and reactant for each elementary reaction
    def get_delta_E(self):
        return np.subtract(self.product_energy_array, self.reactant_energy_array)

    # calculates the total energy of all species that are reactants for each reaction
    def find_Er(self):
        self.reactant_energy_array = np.sum(
            np.multiply(self.species_energy_array, self.reactant_coefficient_array),
            axis=1,
        )

    # calculates the total energy of all species that are products for each reaction
    def find_Ep(self):
        self.product_energy_array = np.sum(
            np.multiply(self.species_energy_array, self.product_coefficient_array),
            axis=1,
        )

    # creates the Ea array = 1/3/5kJ + max{Er, Ep}
    # calculates the activation energies, where the values are ENERGY_BARRIER plus the max of (Er, Ep) for each reaction
    # the ENERGY_BARRIER is a dictionary so that each elementary reaction in a puzzle can have its own tailored barrier
    def find_Ea(self):
        if self.activated_energy_array is None:
            Ea_scaling_factor = Experiment.ENERGY_BARRIER_DICTIONARY["medium"]
        else:
            Ea_scaling_factor = [
                Experiment.ENERGY_BARRIER_DICTIONARY[i]
                for i in self.activated_energy_array
            ]
        self.activated_energy_array = np.add(
            np.maximum(self.reactant_energy_array, self.product_energy_array),
            Ea_scaling_factor,
        )

    def time_points(self, start_time: float) -> np.ndarray:
        """The times at which to solve one step_size of the reaction from `start_time`."""
        if not self.stiff:
            return np.linspace(
                start_time, start_time + self.step_size, num=self.num_steps
            )
        late = np.linspace(
            0.0, self.step_size, num=self.num_steps - self.KINETICS_EARLY_STEPS
        )
        early = np.geomspace(
            self.KINETICS_FIRST_TIME,
            late[1],
            num=self.KINETICS_EARLY_STEPS,
            endpoint=False,
        )
        return start_time + np.concatenate([late[:1], early, late[1:]])

    def light_change(self, conc: np.ndarray):
        """d[species]/dt from the lit lamp alone, in this experiment's time units."""
        if self.light is None:
            return 0.0
        return self.light.rate_of_change(conc, self.time_unit or 1.0)

    def find_rate_constant(self):
        """
        Calculates the rate constants for each reaction; using the species energy, the activated energy.
        """
        if self.kinetics is not None:
            self.find_published_rate_constants()
            return
        # create the Er and Ep from the provided Es
        self.find_Er()
        self.find_Ep()
        # Ea depends on the Er/Ep, so it needs to be calculated after them:
        self.find_Ea()

        # Fill the array with the Rate constant values. The formulas are:
        # e^{(Er - Ea) / RT}
        # e^{(Ep - Ea) / RT}
        self.reactant_rate_constants = np.exp(
            (self.reactant_energy_array - self.activated_energy_array) / self.RT
        )
        self.product_rate_constants = np.exp(
            (self.product_energy_array - self.activated_energy_array) / self.RT
        )

        # Fill the theoretical_Keq_array, which depends on the rate constant.
        # Calculates an array of Keq's for each elementary reaction, based on the theoretical definition.
        # This only makes sense for 'true' models, where the elementary reaction rates can be exactly calculated.
        self.theoretical_Keq_array = (
            self.reactant_rate_constants / self.product_rate_constants
        )

    def find_published_rate_constants(self):
        """
        Take the rate constants from the published kinetics at this temperature.

        The forward rates come from the Arrhenius parameters, the reverse rates from
        the real equilibrium constants. Time is then rescaled so that half of the
        reaction is over after KINETICS_HALF_TIME units.
        """
        equilibrium_constants = self.kinetics.equilibrium_constants(
            self.coefficient_array, self.temp
        )
        if self.time_unit is None:
            per_second = KINETICS.make_rate_function(
                self.coefficient_array,
                self.reactant_coefficient_array,
                self.product_coefficient_array,
                self.kinetics.channels(self.reactant_coefficient_array, self.temp, 1.0),
                equilibrium_constants,
            )
            half_time = KINETICS.half_reaction_time(
                per_second,
                self.coefficient_array,
                self.reaction_profile[0],
                light=self.light,
            )
            self.time_unit = half_time / Experiment.KINETICS_HALF_TIME
        self.rate_channels = self.kinetics.channels(
            self.reactant_coefficient_array, self.temp, self.time_unit
        )
        # For the log: [M] counts as 1 here, and a falloff channel shows k∞.
        self.reactant_rate_constants = np.bincount(
            self.rate_channels.owners,
            weights=self.rate_channels.constants,
            minlength=self.number_of_reactions,
        )
        self.product_rate_constants = (
            self.reactant_rate_constants / equilibrium_constants
        )
        self.theoretical_Keq_array = equilibrium_constants

    def find_reaction_rate_function(self):
        """
        Creates a reaction rate function based on the reactant and product rate constants.
        This function calculates the reaction rate for each elementary reaction based on the concentrations
        of the reactants and products.
        """
        if self.kinetics is not None:
            self.reaction_rate_function = KINETICS.make_rate_function(
                self.coefficient_array,
                self.reactant_coefficient_array,
                self.product_coefficient_array,
                self.rate_channels,
                self.theoretical_Keq_array,
            )
            return

        def reaction_rate(conc):
            reactant_rates = self.reactant_rate_constants * np.prod(
                conc**self.reactant_coefficient_array, axis=1
            )
            product_rates = self.product_rate_constants * np.prod(
                conc**self.product_coefficient_array, axis=1
            )
            if self.rate_factors is not None:
                return (reactant_rates - product_rates) * self.rate_factors(conc)
            return reactant_rates - product_rates

        self.reaction_rate_function = reaction_rate

    def find_experimental_Keq_array(self, job_id: str = "unknown job") -> np.ndarray:
        """
        Calculate an array of equilibrium constants (Keq) for each elementary reaction using numerical approximation.

        This method is intended for 'solution/proposed' models, where Keq is determined based on the concentrations
        of reacting species. The equilibrium constants are calculated as the ratio of concentrations of species
        when the reaction profile has reached a steady state or 'plateau'.
        """
        logger = logging.getLogger(job_id).getChild("find_experimental_Keq_array")
        logger.debug("               Finding Keq array empirically...")
        # Select a point in the reaction profile which is approximately the beginning of the 'plateau'.
        initial_timestep = self.find_flat_region(job_id, remove=False)
        # Without a plateau, the last moment is the closest to equilibrium.
        if initial_timestep == 0:
            initial_timestep = -1
        # Calculate the average of each chemical species over this 'plateau'.
        # This is the concentration at equilibrium. ['S1'mean, 'S2'mean, ...., 'Sa'mean]
        concentrations = np.nanmean(self.reaction_profile[initial_timestep:], axis=0)
        # take product of ([A]^a * [B]^b * ... etc) for each elementary reaction
        logger.debug(
            "                 concentrations at equilibrium: "
            + HANDY.np_repr(concentrations)
        )
        logger.debug(
            "                 coefficient_array: "
            + HANDY.np_repr(self.coefficient_array)
        )
        Keq = np.prod(np.power(concentrations, self.coefficient_array), axis=1)
        Keq = np.nan_to_num(Keq)
        logger.debug(f"                 Experimental Keq: {Keq}")
        self.experimental_Keq_array = Keq
        return Keq

    def find_reaction_profile(
        self,
        job_id: str = "unknown job",
        input_concentration=None,
        diagnostic_output=False,
    ):
        """
        Solves the coupled ode's, effectively 'runs' the experiment
        Remember that the goal here is to find the 'plateau' - i.e. when the change in the Keq since the last 'step' is below some threshold we consider the reaction as 'completed'
        input_concentration allows us to optionally replace the reaction_profile currently stored in the experiment object
        diagnostic_output is a boolean parameter that, by default, supresses the large amount of possible output from the ode solver
        """
        logger = logging.getLogger(job_id).getChild("find_reaction_profile")

        # the 'calculation' step
        def condition_elementary(conc, t=None):
            # [a,b,c,d,e](powered 'down') = they're pushed down [x,0,0,0,0] the x locations of a 2D array
            # but then multiplied across the other dimension, so [a1,b1,c1,d1,e1]
            # transpose the first array(rotate southwest at leftmost point)
            # multiply across and sum downwards
            reaction_array = self.reaction_rate_function(conc)
            # This is the dY/dt, the change in concentration over time.
            return np.dot(reaction_array, self.coefficient_array) + self.light_change(
                conc
            )

        self.slice_counter = 0
        self.time_slicee = None

        # for diagnostic purposes
        def condition_elementary_diagnostic(conc):
            dYdt = condition_elementary(conc)
            # not 100% sure on what's happening here
            self.slice_counter = (
                (self.slice_counter + 1)
                if (self.slice_counter + 1 < len(self.time_slicee))
                else 0
            )
            return dYdt

        # the two floats that we use to compare each step
        previous_ln_Keq = None

        # if new concentrations are provided then 'reset' any previously held values
        if input_concentration is not None:
            ode_conc = input_concentration
            self.time_array = None
            self.reaction_profile = None
        # otherwise use the stored values
        else:
            ode_conc = self.reaction_profile[0, :]
            self.reaction_profile = None

        # the 'calculation' loop
        logger.info("				Calculating... ")
        for current_Keq_step in range(1, self.max_Keq_steps + 1):

            # if the time_array is not empty then we want to continue from the end of it, otherwise start at 0
            start_time = self.time_array[-1] if (self.time_array is not None) else 0
            # generate time points over which the odeint solves the coupled ode's, i need refactor this part to be a lot cleaner
            self.time_slicee = self.time_points(start_time)

            # solve the couple ode's, with or with extra output
            if diagnostic_output:
                ode_solution, infodict = odeint(
                    condition_elementary_diagnostic,
                    ode_conc,
                    self.time_slicee,
                    full_output=diagnostic_output,
                    atol=self.abserr,
                    rtol=Experiment.relerr,
                    ixpr=True,
                )
            elif self.stiff:
                # LSODA (odeint) gives up on explosive chains such as H2 + O2
                # with radicals near 1e-30; SciPy's BDF solver does not.
                solution = solve_ivp(
                    lambda _t, conc: condition_elementary(conc),
                    (self.time_slicee[0], self.time_slicee[-1]),
                    ode_conc,
                    method="BDF",
                    t_eval=self.time_slicee,
                    atol=self.abserr,
                    rtol=Experiment.relerr,
                )
                if not solution.success:
                    logger.error("The ODE solver failed: %s", solution.message)
                # It stops early if it failed; keep what it solved.
                self.time_slicee = solution.t
                ode_solution = solution.y.T
            else:
                ode_solution = odeint(
                    condition_elementary,
                    ode_conc,
                    self.time_slicee,
                    atol=self.abserr,
                    rtol=Experiment.relerr,
                )
            # only compare the previous Keq with the current Keq if we have a previous Keq
            if previous_ln_Keq is not None:
                # logger.info("\n\n=============================== Not the last Keq ===============================")
                # store the 'step' that we just took in the experiment object's private members
                self.time_array = np.concatenate(
                    (self.time_array, self.time_slicee), axis=0
                )
                self.reaction_profile = np.concatenate(
                    (self.reaction_profile, ode_solution), axis=0
                )

                # logger.info(str(self.reaction_profile.shape)
                # 	+ "\n" + HANDY.np_repr(self.time_slicee)
                # 	+ "\n" + HANDY.np_repr(ode_solution)
                # 	)

                # calculate the Keq array and take the log
                self.find_experimental_Keq_array(job_id)
                current_ln_Keq = np.log(self.experimental_Keq_array)

                # compare the last and the current Keq
                if np.all(
                    np.fabs(current_ln_Keq - previous_ln_Keq)
                    < np.asarray(
                        [self.Keq_threshold for x in range(self.number_of_reactions)]
                    )
                ):
                    logger.info("" + str(int(start_time)) + " -- close enough!")
                    break
                else:
                    previous_ln_Keq = current_ln_Keq
                    logger.info(
                        "" + str(int(start_time)) + "..."
                    )  # start_time -> start_time/experiment.step_size

            # we need to run at least one more time before we can check conditions
            else:
                # logger.info("\n\n=============================== First Keq ===============================")
                # store the 'step' that we just took in the experiment object's private members
                self.time_array = self.time_slicee
                self.reaction_profile = ode_solution
                # logger.info(str("") + HANDY.np_repr(self.time_slicee) + "\n" + HANDY.np_repr(ode_solution))

                # calculate the Keq array and take the log
                self.find_experimental_Keq_array(job_id)
                previous_ln_Keq = np.log(self.experimental_Keq_array)

            # the initial concentrations for the next 'step'
            ode_conc = self.reaction_profile[-1, :]
        # if we don't break from the loop then we didn't reach a 'plateau' as defined by our
        else:
            if self.max_Keq_steps > 1:
                HANDY.warning(
                    "				We reached our max_Keq_steps without finding an 'appropriate' Keq"
                )

    def slice_array_by_time(
        self,
        job_id: str,
        array_to_slice: Optional[np.ndarray] = None,
        start: Optional[float] = None,
        end: Optional[float] = None,
    ):
        """
        Returns a slice of `array_to_slice` based on the provided start and end times.
        If `array_to_slice` is None, it defaults to the experiment's `reaction_profile`.
        If `start` or `end` is None, the full array is returned.
        Boundary checks are performed to ensure that the start and end times are within the range of the `time_array`.
        """
        logger = logging.getLogger(job_id).getChild("get_reaction_profile")
        if array_to_slice is None:
            # if no array_to_slice is provided, we use the reaction_profile
            array_to_slice = self.reaction_profile
            logger.info(
                "               No array to slice provided, using the reaction profile."
            )
        if start is None or end is None:
            logger.info(
                "               No slice input provided, returning the full reaction profile."
            )
            return array_to_slice
        if self.time_array is None:
            logger.info(
                "               No time array available, returning the full reaction profile."
            )
            return array_to_slice
        start_time = float(start)
        end_time = float(end)
        # Boundary checks for the start and end times.
        if end_time >= self.time_array[-1]:
            logger.warning(
                f"               End time selected, {end_time}, is larger than the time-array. "
                f"Slicing up to the last available time, {self.time_array[-1]}."
            )
            end_time = self.time_array[-1]
        if start_time >= self.time_array[-1]:
            logger.warning(
                f"               Start time selected, {start_time}, is larger than the time-array. "
                f"Slicing up to the last available time, {self.time_array[-1]}."
            )
            start_time = self.time_array[-1]
        if start_time < self.time_array[0]:
            logger.warning(
                f"               Start time selected, {start_time}, is smaller than the first time value. "
                f"Slicing from the first available time, {self.time_array[0]}."
            )
            start_time = self.time_array[0]
        if end_time < self.time_array[0]:
            logger.warning(
                f"               End time selected, {end_time}, is smaller than the first time value. "
                f"Slicing from the first available time, {self.time_array[0]}."
            )
            end_time = self.time_array[0]
        if start_time > end_time:
            logger.warning(
                f"               Start time {start_time} should be earlier than end time {end_time}. "
                f"Reversing the order."
            )
            start_time, end_time = end_time, start_time
        logger.info(
            f"               Slicing the {start_time}~{end_time} part from the time-array with a length of "
            f"{self.time_array[-1]:.2f}."
        )
        # creating the masking array to select the sliced versions of the reaction_profile.
        condition = (self.time_array >= start_time) & (self.time_array <= end_time)
        return array_to_slice[condition]

    def get_matrix_rate_solution(self, job_id: str = "unknown job"):
        """
        Fit this experiment's rate constants to its own curves (see
        fit_from_plateau_jointly, which this calls with this experiment alone).
        """
        return fit_from_plateau_jointly([self], job_id)

    def mass_action_system(
        self, equilibrium_constants: np.ndarray, job_id: str = "unknown job"
    ) -> tuple[np.ndarray, np.ndarray]:
        """
        Build this experiment's share of the least-squares problem for the forward
        rate constants f: the normal equations M f = X, given each reaction's Keq.

        Several experiments of the same mechanism at the same temperature share
        their rate constants, so their M and X simply add up.

        Notes:
            - The method slices the concentration and time arrays to focus on a specific time range for
              rate constant extraction.
            - It calculates the change in concentration over time (dS/dt) and reshapes the arrays to
              facilitate matrix operations.
            - The equilibrium constant (Keq) is determined experimentally and used to compute the Q value,
              which represents the reaction quotient.
            - The method constructs matrices (A, M, X), which fit_from_plateau_jointly solves for the
              rate constants.
        """
        logger = logging.getLogger(job_id).getChild("get_matrix_rate_solution")
        # get the concentration values and trim the dSdt to match the sample size
        slice_of_concentrations = self.slice_array_by_time(
            job_id=job_id,
            array_to_slice=self.reaction_profile,
            start=Experiment.RATE_CONSTANT_EXTRACTION_START_POINT,
            end=Experiment.RATE_CONSTANT_EXTRACTION_END_POINT,
        )
        logger.debug(
            f"               Concentrations over the selected period of time is in an array of shape {slice_of_concentrations.shape}"
            # + ":\n                 " + HANDY.np_repr(slice_of_concentrations).replace("\n", "\n                 ")
        )

        slice_of_time = self.slice_array_by_time(
            job_id=job_id,
            array_to_slice=self.time_array,
            start=Experiment.RATE_CONSTANT_EXTRACTION_START_POINT,
            end=Experiment.RATE_CONSTANT_EXTRACTION_END_POINT,
        )

        # Calculate the change in concentration over time for each species (dS/dt).
        # This is finite‐difference approximations of the time‐derivatives.
        # dS is the change in concentration, it is a 2D tensor of shape (n-1, number_of_species).
        dS = np.diff(slice_of_concentrations, axis=0)
        # dt is the change in time, it is a 1D tensor of shape (n-1,).
        dt = np.diff(slice_of_time)
        # `.reshape(-1, 1)` converts the row vector into a column vector. That is, from shape (n-1,) to (n-1, 1).
        # Equivalently, you can use `[:, np.newaxis]`.
        dSdt = dS / dt.reshape(-1, 1)

        # Trim the first elements off the concentration matrix to match the length of the dS/dt matrix.
        slice_of_concentrations = slice_of_concentrations[1:]
        # Reshape the concentration array to be a 3D tensor, where the first dimension is the number of time points, the second dimension is 1 (to allow for broadcasting), and the third dimension is the number of species.
        slice_of_concentrations = slice_of_concentrations.reshape(
            -1, 1, self.number_of_species
        )
        logger.debug(
            f"               We reshaped `slice_of_concentrations` to {slice_of_concentrations.shape}"
            # + ":\n                 " + HANDY.np_repr(slice_of_concentrations).replace("\n", "\n                 ")
        )

        # Do the same to dS/dt, so that it is a 3D tensor with the same shape as `slice_of_concentrations`.
        logger.debug(f"               dS/dt is of shape {dSdt.shape}.")
        dSdt = dSdt.reshape(-1, 1, self.number_of_species)
        logger.debug(
            f"               We reshaped `dS/dt` to {dSdt.shape}"
            # + ":\n                 " + HANDY.np_repr(dSdt).replace("\n", "\n                 ")
        )

        table = tabulate(
            self.reactant_coefficient_array,
            headers=self.species_array,
            floatfmt=".4g",
            tablefmt="github",
        )
        logger.info(
            f"               Reactant coefficients, Coef(f), is a {self.reactant_coefficient_array.shape}"
            f" array:\n                 "
            + str(table).replace("\n", "\n                 ")
        )
        table = tabulate(
            self.product_coefficient_array,
            headers=self.species_array,
            floatfmt=".4g",
            tablefmt="github",
        )
        logger.info(
            f"               Product coefficients, Coef(b), is a {self.product_coefficient_array.shape}"
            f" array:\n                 "
            + str(table).replace("\n", "\n                 ")
        )

        emKeq = equilibrium_constants
        Q = self.get_mass_action_imbalance(emKeq, slice_of_concentrations)
        logger.debug(f"               `Q` is a {Q.shape} array.")

        # logger.info(exKeq.shape, Q.shape, self.number_of_reactions ,self.reactant_coefficient_array.shape, self.product_coefficient_array.shape)
        # reshape, and handling any NaN's
        Q = Q.reshape(-1, self.number_of_reactions, 1)
        Q = np.nan_to_num(Q)
        logger.debug(f"               We reshaped `Q` to {Q.shape}.")

        # the next part is our matrix-based solution to determining rate constants.
        # The problem is that we don't have a handle on the unique solutions yet.
        # TODO: I still need to implement the zero vector isolation removal function.
        # read the documentation here to explain what A,M,inverse M and so forth are doing.

        # Create the A matrix by broadcasting the coefficient array and multiplying with Q.
        A = self.coefficient_array[None, :, :] * Q
        logger.info(
            f"               A is a {A.shape} array, "
            f"corresponding to (num_time_points, num_reactions, num_species)."
        )

        # construct the M matrix
        M = np.einsum("iaj,ibj->ab", A, A)
        logger.info(f"               M is a {M.shape} array.")

        # construct the X matrix
        X = np.zeros((self.number_of_reactions, 1), dtype=float)
        for a in range(self.number_of_reactions):
            X[a] = np.sum(dSdt[:, 0, :] * A[:, a, :])

        return M, X

    def fit_rate_constants_with_known_Keq(
        self, equilibrium_constants: np.ndarray, job_id: str = "unknown job"
    ) -> np.ndarray:
        """
        Fit forward rate constants to this experiment's own curves, knowing each
        Keq (see fit_with_known_Keq_jointly, which this calls with this experiment
        alone).
        """
        return fit_with_known_Keq_jointly([self], equilibrium_constants, job_id=job_id)

    def known_Keq_system(
        self, equilibrium_constants: np.ndarray, time_scale: float = 1.0
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray | float]:
        """
        This experiment's share of the fit in fit_with_known_Keq_jointly.

        Returns the driving force (the integral of fr - br / Keq per reaction, at
        each time, times any third-body factor), the change of each species since
        the start, less what a lit lamp did, the concentrations, the
        stoichiometric coefficients, and how much the lamp has moved through each
        species (0 without a lamp), all over the fitting window. When the
        experiment has radicals, every per-species array gets one more column:
        the radicals' total. `time_scale` converts this experiment's time units
        into the units shared by the joint fit; the lamp's part is in amounts, so
        it needs none.
        """
        assert self.time_array is not None, "Fitting needs the measured curves."
        all_times = np.asarray(self.time_array)
        start = Experiment.RATE_CONSTANT_EXTRACTION_START_POINT
        end = Experiment.RATE_CONSTANT_EXTRACTION_END_POINT
        in_window = (all_times >= start) & (all_times <= end)
        times, index = np.unique(all_times[in_window], return_index=True)
        concentrations = self.reaction_profile[in_window][index]

        forward = np.prod(
            concentrations[:, None, :] ** self.reactant_coefficient_array[None], axis=2
        )
        backward = np.prod(
            concentrations[:, None, :] ** self.product_coefficient_array[None], axis=2
        )
        imbalance = forward - backward / equilibrium_constants
        if self.rate_factors is not None:
            imbalance = imbalance * self.rate_factors(concentrations)
        driving_force = cumulative_trapezoid(
            imbalance, times * time_scale, axis=0, initial=0
        )
        # The lamp's steps run at a known rate, so only the rest needs fitting.
        change = concentrations - concentrations[0]
        # How much has flowed through each species by each time from the lamp,
        # for the weights.
        light_flow = 0.0
        if self.light is not None:
            change = change - cumulative_trapezoid(
                self.light_change(concentrations), times, axis=0, initial=0
            )
            light_flow = cumulative_trapezoid(
                self.light.flow(concentrations, self.time_unit or 1.0),
                times,
                axis=0,
                initial=0,
            )
        coefficients = self.coefficient_array
        # Radicals: species that stay far below the reagents. A chain's fast
        # propagation steps keep their total constant, so the total isolates
        # the slow steps that start and end chains, which the per-species
        # equations drown in noise.
        peaks = np.abs(concentrations).max(axis=0)
        radicals = (peaks > 0) & (peaks < Experiment.RADICAL_FRACTION * peaks.max())
        if radicals.any():
            total = radicals.astype(float)[:, None]
            coefficients = np.hstack([coefficients, coefficients @ total])
            concentrations = np.hstack([concentrations, concentrations @ total])
            change = np.hstack([change, change @ total])
            if isinstance(light_flow, np.ndarray):
                light_flow = np.hstack([light_flow, light_flow @ total])
        return driving_force, change, concentrations, coefficients, light_flow

    def get_mass_action_imbalance(
        self, emKeq: np.ndarray, slice_of_concentrations: np.ndarray
    ) -> np.ndarray:
        """
        Calculate the mass action imbalance (Q) for a set of chemical reactions.
        This method computes the reaction quotient (Q) for each elementary reaction based on the concentrations of the
        reactants and products at a given time point, scaling the latter with the empirically-determined equilibrium
        constant (Keq).

        The formula used is $Q = (∏[R_j]^{μ_j}) − (∏[P_i]^{ν_i} / Keq)$.

        See [Law of mass action](https://en.wikipedia.org/wiki/Law_of_mass_action) for more details.

        Distinguish this with the reaction quotient, another quantity often denoted with Q, which is the ratio of the
        concentrations of products to reactants at a given time point, without scaling by the equilibrium constant.

        @param emKeq: The experimental equilibrium constant for each reaction.
        @param slice_of_concentrations: A 3D array of concentrations of species at different time points.
        @return: A 1D array of the mass action imbalance (Q) for each reaction.
        """
        # reshape, and handling any NaN's
        exKeq = emKeq.reshape(1, -1)
        exKeq = np.nan_to_num(exKeq)
        # calculate the Q value (Rate = f * Q)
        # this is why we reshaped our arrays
        forward_rates = np.prod(
            np.power(slice_of_concentrations, self.reactant_coefficient_array),
            axis=2,
        )
        reverse_rates = np.prod(
            np.power(slice_of_concentrations, self.product_coefficient_array),
            axis=2,
        )
        return forward_rates - reverse_rates / exKeq

    def find_flat_region(
        self, job_id: str, threshold: float = 1e-15, remove: bool = True
    ) -> int:
        """
        The simulation may have run way longer than necessary, resulting in a flat region in the reaction profile.
        This makes the graph hard to read, so we want to remove the flat region at the end of the reaction profile.

        @return cutoff: The number of time-steps to keep in the reaction profile after removing the flat region.
        """
        logger = logging.getLogger(job_id).getChild("remove_flat_region")
        if self.time_array is None or self.reaction_profile is None:
            logger.warning(
                "               No time array or reaction profile available. Cannot find flat region."
            )
            return 0
        # Sample 1% moments of the reaction profile (but no more than 100 and at least 10, unless we don't have
        # that many time steps, in each case we use all time steps) to find the flat region.
        N = self.time_array.shape[0]
        # Ideally, we want to sample 1% of the reaction profile. How many time-steps is that?
        n = N // 100
        # We want to sample at least 10 time-steps.
        n = max(n, 10)
        # But we don't want to sample more than 100 time-steps.
        n = min(n, 100)
        # If we have less than 100 time-steps, we sample all of them.
        num_samples = min(N, n)
        stride = max(1, N // num_samples)
        logger.info(
            f"               Sampling the reaction profile every {stride} time-steps to find the flat region."
            f" That's {num_samples} points sampled from {N} time-steps available."
        )
        sampled_profile = self.reaction_profile[::stride]
        # The curves may also hold still for a while before anything happens, so
        # look for the last change, not for the first two samples alike.
        changes = [
            i
            for i in range(1, len(sampled_profile))
            if not np.allclose(
                sampled_profile[i], sampled_profile[i - 1], atol=threshold
            )
        ]
        if changes and changes[-1] == len(sampled_profile) - 1:
            logger.info("               No flat region found in the reaction profile.")
            return 0
        if changes:
            cutoff = stride * (changes[-1] + 1)
        else:
            # Nothing ever happens: keep the first bit of the run.
            first_bit = (self.time_array[-1] - self.time_array[0]) / num_samples
            cutoff = max(
                1, int(np.searchsorted(self.time_array, self.time_array[0] + first_bit))
            )
        logger.info(
            f"               Concentrations approximately reach equilibrium at {cutoff / N * 100:.2f}% "
            f"of the calculated length. Cutting off the reaction profile at {cutoff} time-steps."
        )
        if remove:
            self.time_array = self.time_array[:cutoff]
            self.reaction_profile = self.reaction_profile[:cutoff]
        return cutoff


def plateau_equilibrium_constants(
    models: list["Experiment"], job_id: str = "unknown job"
) -> np.ndarray:
    """
    Each reaction's Keq, read off the plateau of every experiment's curves.

    With several experiments, the Keq of a reaction is the geometric mean over the
    experiments where it is a positive, finite number: Keq depends only on the
    temperature, so one value must serve every starting mix.
    """
    values = np.array([model.find_experimental_Keq_array(job_id) for model in models])
    usable = np.isfinite(values) & (values > 0)
    logs = np.where(usable, np.log(np.where(usable, values, 1.0)), 0.0)
    counts = usable.sum(axis=0)
    mean = np.exp(logs.sum(axis=0) / np.maximum(counts, 1))
    return np.where(counts > 0, mean, values[0])


def fit_from_plateau_jointly(
    models: list["Experiment"], job_id: str = "unknown job"
) -> np.ndarray:
    """
    Fit one set of rate constants to the curves of several experiments.

    The experiments share a mechanism and a temperature but start from different
    mixes. Each Keq comes from the plateaus (plateau_equilibrium_constants); the
    forward rate constants solve the summed normal equations of every experiment.
    Every model gets the same rate constants.

    No rate constant can be negative: a step that could only help by running
    backwards in time gets 0 and changes nothing.

    Returns a (number_of_reactions, 2) array of forward and backward rate constants.
    """
    logger = logging.getLogger(job_id).getChild("get_matrix_rate_solution")
    emKeq = plateau_equilibrium_constants(models, job_id)
    systems = [model.mass_action_system(emKeq, job_id) for model in models]
    M = np.sum([system[0] for system in systems], axis=0)
    X = np.sum([system[1] for system in systems], axis=0)
    # A step that runs in no experiment stays at 0: nothing shows its rate.
    seen = np.diag(M) > 0
    f_guess = np.zeros(len(emKeq))
    b_guess = np.zeros(len(emKeq))
    # With M = V diag(w) V^T, M f = X are the normal equations of a smaller
    # least-squares problem, which can be solved for f >= 0. Steps that only
    # repeat what others do have w near 0.
    e_values, e_vectors = np.linalg.eigh(M[np.ix_(seen, seen)])
    usable = e_values > Experiment.EIGENVALUE_TOLERANCE
    roots = np.sqrt(e_values[usable])
    basis = e_vectors[:, usable].T
    f_guess[seen], _ = nnls(basis * roots[:, None], (basis @ X[seen, 0]) / roots)
    b_guess[seen] = f_guess[seen] / emKeq[seen]
    for model in models:
        model.reactant_rate_constants = f_guess
        model.product_rate_constants = b_guess
    logger.info(
        f"			reactant rate constants: {f_guess}\n"
        f"           product rate constants: {b_guess}"
    )
    return np.column_stack([f_guess, b_guess])


def fit_with_known_Keq_jointly(
    models: list["Experiment"],
    equilibrium_constants: np.ndarray,
    time_scales: Optional[list[float]] = None,
    job_id: str = "unknown job",
) -> np.ndarray:
    """
    Fit forward rate constants to the measured curves of several experiments,
    knowing each Keq.

    This is the fit for puzzles with published kinetics. Thermochemistry is
    public knowledge, so each proposed reaction's Keq comes from real data, and
    only one rate constant per reaction is unknown. The curves then obey

        C(t) - C(0) = sum over reactions of  nu * kf * integral of (fr - br / Keq) dt

    which is linear in kf, so non-negative least squares solves it. The integral
    form is far less noisy than finite differences.

    Radicals sit in a quasi-steady state: their concentrations are tiny but the
    rates through them are not. Each species' equation is therefore weighted by
    how much flows through it, estimated from the previous pass; the first pass
    weights by concentration.

    The experiments share a mechanism and a temperature but may start from
    different mixes; the equations of all of them are solved together. Each may
    count time in its own units: `time_scales` gives, per experiment, how many
    shared units one of its own is (by default 1). Each model gets the fitted
    constants converted into its own time units.

    Returns a (number_of_reactions, 2) array of forward and backward rate
    constants, in the shared time units.
    """
    logger = logging.getLogger(job_id).getChild("fit_rate_constants_with_known_Keq")
    if time_scales is None:
        time_scales = [1.0] * len(models)
    systems = [
        model.known_Keq_system(equilibrium_constants, scale)
        for model, scale in zip(models, time_scales)
    ]
    number_of_reactions = models[0].number_of_reactions

    def species_scale(
        rate_constants: Optional[np.ndarray],
        driving_force: np.ndarray,
        concentrations: np.ndarray,
        coefficient_array: np.ndarray,
        light_flow: np.ndarray | float,
    ) -> np.ndarray:
        """How much moves through each species of one experiment: by
        concentration at first, then by the flow these rate constants imply,
        plus what the lamp moves."""
        if rate_constants is None:
            scale = np.abs(concentrations).max(axis=0)
        else:
            flow = (
                np.abs(rate_constants * driving_force)[:, :, None]
                * np.abs(coefficient_array)[None]
            )
            scale = (flow.sum(axis=1) + light_flow).max(axis=0)
        # A species that neither changes nor carries flow tells nothing;
        # give it the largest scale so it cannot dominate.
        return np.where(scale > 0, scale, scale.max() if scale.max() > 0 else 1.0)

    def misfit(rate_constants: np.ndarray) -> float:
        """The misfit over every experiment, under the weights these rate
        constants imply."""
        return sum(
            weighted_misfit(
                rate_constants,
                driving_force,
                change,
                coefficient_array,
                species_scale(
                    rate_constants,
                    driving_force,
                    concentrations,
                    coefficient_array,
                    light_flow,
                ),
            )
            for (
                driving_force,
                change,
                concentrations,
                coefficient_array,
                light_flow,
            ) in systems
        )

    rate_constants: Optional[np.ndarray] = None
    passes = []
    for _ in range(Experiment.KNOWN_KEQ_FIT_PASSES):
        designs, targets = [], []
        for (
            driving_force,
            change,
            concentrations,
            coefficient_array,
            light_flow,
        ) in systems:
            weight = 1.0 / species_scale(
                rate_constants,
                driving_force,
                concentrations,
                coefficient_array,
                light_flow,
            )
            designs.append(
                np.stack(
                    [
                        (
                            coefficient_array[r][None, :]
                            * driving_force[:, r][:, None]
                            * weight
                        ).ravel()
                        for r in range(number_of_reactions)
                    ],
                    axis=1,
                )
            )
            targets.append((change * weight).ravel())
        design = np.concatenate(designs)
        norms = np.linalg.norm(design, axis=0)
        norms[norms == 0] = 1.0
        solution, _ = nnls(design / norms, np.concatenate(targets))
        rate_constants = solution / norms
        passes.append(rate_constants)

    # The passes need not settle: on a radical chain they can swing between two
    # fits. Keep the pass that fits best under the weights it implies.
    rate_constants = min(passes, key=misfit)
    for model, scale in zip(models, time_scales):
        model.reactant_rate_constants = rate_constants * scale
        model.product_rate_constants = rate_constants * scale / equilibrium_constants
        model.theoretical_Keq_array = equilibrium_constants
    logger.info(
        f"			forward rate constants: {rate_constants}\n"
        f"           backward rate constants: {rate_constants / equilibrium_constants}"
    )
    return np.column_stack([rate_constants, rate_constants / equilibrium_constants])


def weighted_misfit(
    rate_constants: np.ndarray,
    driving_force: np.ndarray,
    change: np.ndarray,
    coefficients: np.ndarray,
    scale: np.ndarray,
) -> float:
    """
    How far the curves these forward rate constants predict are from the measured
    change, each species divided by its scale (see fit_with_known_Keq_jointly).
    """
    predicted = (driving_force * rate_constants) @ coefficients
    return float(np.sum(((predicted - change) / scale) ** 2))

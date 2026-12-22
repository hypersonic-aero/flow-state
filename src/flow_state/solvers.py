"""
Solvers for computing FlowState from various input combinations.

All functions take some known inputs and return a complete FlowState.
Some use direct computation, others use iteration (bisection) internally.
"""

# --------------------------------------------------
# load necessary modules
# --------------------------------------------------

from __future__ import annotations

import copy
import math
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import numpy as np
from atmosphere_models import get_atmosphere_model
from gas_models.registry import get_gas
from gas_models.thermo import PerfectGas
from gas_models.transport import Sutherland, TransportModel, transport_model_to_spec

from flow_state.core import FlowState
from flow_state.isentropic import stag_to_stat, stat_to_stag
from flow_state.math_utils import bisect
from flow_state.turbulence import kolmogorov_scales, taylor_scales
from flow_state.units import (
    ValueWithUnit,
    convert_length,
    convert_pressure,
    convert_temperature,
    convert_velocity,
)

# --------------------------------------------------
# constants
# --------------------------------------------------

# the flow inputs of solve(); error messages list inputs in this order
SOLVE_INPUTS = ("pres", "temp", "mach", "uvel", "pres_stag", "temp_stag", "altitude", "re1")

# search range of the altitude for a target re1 [m] (geometric): the USSA76
# layer model, up to where flight in the continuum regime is still common
ALTITUDE_SEARCH_RANGE = (0.0, 86000.0)

# Mach range searched for a target re1 at given stagnation conditions: the re1
# peak is found in it, and the default solution lies between the peak and its
# upper end (the high-Mach side)
MACH_SEARCH_RANGE = (0.01, 20.0)

# Prandtl number of a state with a transport model, when none is given [-]
DEFAULT_PR = 0.71


# --------------------------------------------------
# helper: resolve atmosphere model from string or callable
# --------------------------------------------------


def _resolve_atmosphere(
    atm: str | Callable,
) -> tuple[Callable, str]:
    """
    Resolve atmosphere model from string name or callable.

    Args:
        atm: A model name ("ussa76", "cira86") or a callable atmosphere.

    Returns:
        (callable, model_name) tuple: the name given; for an instance its
        class name in lower case (CIRA86, USSA76); for a function its name;
        "custom" for a lambda or anything without a name.
    """

    # a name: the registered model of that name
    if isinstance(atm, str):
        atm_model = get_atmosphere_model(atm)
        atm_name = atm
    else:
        atm_model = atm

        # callable - try to get name from class
        class_name = getattr(atm.__class__, "__name__", None)
        if class_name and class_name not in ("function", "partial"):
            # it's a class instance like CIRA86 or USSA76
            atm_name = class_name.lower()
        else:
            # fallback to function name or "custom"
            function_name = getattr(atm, "__name__", None)
            if function_name is None or function_name == "<lambda>":
                atm_name = "custom"
            else:
                atm_name = function_name

    return atm_model, atm_name


# --------------------------------------------------
# helper: compute re1 from static conditions
# --------------------------------------------------


def _compute_re1(
    pres: float,
    temp: float,
    mach: float,
    gas: PerfectGas,
    transport: TransportModel,
) -> float:
    """
    Compute unit Reynolds number from static conditions.

    Args:
        pres: Static pressure [Pa]
        temp: Static temperature [K]
        mach: Mach number [-]
        gas: Gas model
        transport: Transport model

    Returns:
        Unit Reynolds number rho * U / mu [1/m]
    """

    # density, velocity and viscosity at the static state
    dens = gas.density(pres, temp)
    a = gas.sound_speed(temp)
    uvel = mach * a
    mu = transport.mu(temp)
    re1 = dens * uvel / mu

    return re1


# --------------------------------------------------
# helper: build FlowState from static conditions
# --------------------------------------------------


def _build_state(
    pres: float,
    temp: float,
    mach: float | None,
    uvel: float | None,
    gas: PerfectGas,
    transport: TransportModel | None,
    pr: float | None,
    lref: float,
    notes: str | None,
    provenance: dict,
    altitude: float | None = None,
    atmosphere_model: str | None = None,
) -> FlowState:
    """
    Build FlowState from computed values.

    Args:
        pres: Static pressure [Pa]
        temp: Static temperature [K]
        mach: Mach number [-], or None if uvel is given
        uvel: Velocity [m/s], or None if mach is given (both None: at rest)
        gas: Gas model
        transport: Transport model, or None for no transport properties
        pr: Prandtl number [-], or None for DEFAULT_PR
        lref: Reference length scale [m] for turbulence scales
        notes: Optional notes
        provenance: Provenance dict of the builder
        altitude: Geometric altitude [m], for states from an atmosphere model
        atmosphere_model: Name of the atmosphere model used

    Returns:
        FlowState with every property the inputs give.
    """

    # thermodynamic properties of the gas at the static state
    dens = gas.density(pres, temp)
    a = gas.sound_speed(temp)
    gamma = gas.gamma(temp, pres)
    r_gas = gas.r_gas(temp, pres)
    cp = gas.cp(temp, pres)

    # compute mach/uvel if one is provided
    if mach is not None and uvel is None:
        uvel = mach * a
    elif uvel is not None and mach is None:
        # the Mach number needs a positive speed of sound
        if a > 0:
            mach = uvel / a
        else:
            mach = None

    # transport properties
    mu = None
    nu = None
    re1 = None
    computed_pr = pr

    if transport is not None:
        mu = transport.mu(temp)
        nu = transport.nu(temp, dens)
        if computed_pr is None:
            computed_pr = DEFAULT_PR
        # compute re1 if we have velocity
        if uvel is not None and mu > 0:
            re1 = dens * uvel / mu

    # stagnation conditions (if mach is known)
    pres_stag = None
    temp_stag = None
    dens_stag = None
    enth_stag = None

    if mach is not None:
        pres_stag, temp_stag, dens_stag = stat_to_stag(mach, pres, temp, gamma, r_gas)
        enth_stag = cp * temp_stag

    # reference time scale (needs a positive velocity)
    tref = None
    if uvel is not None and uvel > 0:
        tref = lref / uvel

    # turbulence scales (if transport is available)
    kolmogorov = None
    taylor = None

    if nu is not None and uvel is not None and uvel > 0:
        kolmogorov = kolmogorov_scales(nu, uvel, lref)
        taylor = taylor_scales(nu, uvel, lref)

    # the transport model as a serializable spec
    transport_spec = None
    if transport is not None:
        transport_spec = transport_model_to_spec(transport)

    state = FlowState(
        gas_model=gas.name,
        transport_model=transport_spec,
        pres=pres,
        temp=temp,
        dens=dens,
        a=a,
        mach=mach,
        uvel=uvel,
        mu=mu,
        nu=nu,
        re1=re1,
        cp=cp,
        cv=gas.cv(temp, pres),
        gamma=gamma,
        r_gas=r_gas,
        pr=computed_pr,
        lref=lref,
        tref=tref,
        pres_stag=pres_stag,
        temp_stag=temp_stag,
        dens_stag=dens_stag,
        enth_stag=enth_stag,
        kolmogorov=kolmogorov,
        taylor=taylor,
        altitude=altitude,
        atmosphere_model=atmosphere_model,
        notes=notes,
        provenance=provenance,
    )

    return state


# --------------------------------------------------
# parse value helper function for solve() to handle ValueWithUnit inputs
# --------------------------------------------------
# This function takes a ValueWithUnit and a converter function, and returns the value in SI units
def _parse_value(
    value: ValueWithUnit | None,
    converter: Callable[[float, str], float],
) -> float | None:
    """
    Parse a value that may include a unit tuple.

    If value is a tuple (val, unit), convert to SI using the converter
    If value is a plain float, return as is (assumed SI units)
    If value is None, return None

    Args:
        value: A float in SI units, a (value, unit) tuple, or None.
        converter: Unit conversion to SI, e.g. convert_pressure.

    Returns:
        The value in SI units, or None.
    """

    # check if value is None -> None
    if value is None:
        parsed = None

    # check if value is a tuple -> convert to SI units using converter
    elif isinstance(value, tuple):
        # value is a tuple of (val, unit) -> as specified by ValueWithUnit => split
        val, unit = value
        # convert to SI using the provided converter function (e.g. convert_pressure, convert_temperature)
        parsed = converter(val, unit)

    # keep value as is if none of the previous conditions were met (assumed SI)
    else:
        parsed = value

    return parsed


# --------------------------------------------------
# main solve function that dispatches to specific solvers based on input combinations
# *, at the beginning means all arguments must be passed as keywords for clarity, order doesn't matter
# --------------------------------------------------
def solve(
    # inputs can be provided in any combination, but must be passed as keywords
    *,
    gas: PerfectGas | None = None,
    transport: TransportModel | None = None,
    # static conditions
    pres: ValueWithUnit | None = None,
    temp: ValueWithUnit | None = None,
    mach: float | None = None,
    uvel: ValueWithUnit | None = None,
    # stagnation conditions
    pres_stag: ValueWithUnit | None = None,
    temp_stag: ValueWithUnit | None = None,
    # atmosphere
    altitude: ValueWithUnit | None = None,
    atm: str | Callable = "ussa76",
    # target re1
    re1: float | None = None,
    # reference length for turbulence scales
    lref: ValueWithUnit = 1.0,
    # options
    pr: float | None = None,
    notes: str | None = None,
    meta: dict[str, Any] | None = None,
) -> FlowState:
    """
    Solve for FlowState from any valid combination of inputs.

    Automatically selects the appropriate solver based on which inputs
    are provided. Defaults to air with Sutherland viscosity. The inputs
    given must be exactly one of the valid sets below; every input given is
    used, none is ignored.

    Dimensional inputs can be specified as:
        - A float in SI units: pres=101325
        - A tuple with units: pres=(14.7, "psi"), temp=(70, "F")

    Supported units:
        - Pressure: Pa, psi, atm, bar, torr
        - Temperature: K, C, F, R (Rankine)
        - Length/altitude: m, ft, km, mi
        - Velocity: m/s, ft/s, kts, mph, kph

    Valid input sets (INPUT_SETS):
        - pres, temp                   -> from_pres_temp (at rest, no velocity)
        - pres, temp, mach             -> from_mach_pres_temp
        - pres, temp, uvel             -> from_uvel_pres_temp
        - mach, pres_stag, temp_stag   -> from_mach_pres_stag_temp_stag
        - altitude, mach               -> from_mach_altitude_atmosphere
        - altitude, uvel               -> from_uvel_altitude_atmosphere
        - re1, temp, mach              -> from_re1_temp_mach (solves for pres)
        - re1, pres, mach              -> from_re1_pres_mach (solves for temp)
        - re1, pres_stag, temp_stag    -> from_re1_pres_stag_temp_stag (solves for mach)
        - re1, mach, temp_stag         -> from_re1_mach_temp_stag (solves for pres)
        - re1, mach                    -> from_mach_re1_atmosphere (solves for altitude,
                                          0 to 86 km)

    Examples:
        >>> solve(mach=6, pres_stag=(140, "psi"), temp_stag=420)
        >>> solve(altitude=(30000, "ft"), mach=0.8)
        >>> solve(altitude=(25, "km"), uvel=1800)
        >>> solve(pres=101325, temp=(25, "C"), mach=2.0)

    Args:
        gas: Gas model (default: air)
        transport: Transport model (default: Sutherland for air)
        pres: Static pressure [Pa] or (value, unit)
        temp: Static temperature [K] or (value, unit)
        mach: Mach number [-]
        uvel: Velocity [m/s] or (value, unit)
        pres_stag: Stagnation pressure [Pa] or (value, unit)
        temp_stag: Stagnation temperature [K] or (value, unit)
        altitude: Geometric altitude [m] or (value, unit)
        atm: Atmosphere model - "ussa76", "cira86", or callable (default: "ussa76")
        re1: Target unit Reynolds number [1/m]
        lref: Reference length scale [m] or (value, unit) for turbulence scales (default: 1.0)
        pr: Prandtl number [-]
        notes: Optional notes
        meta: Optional metadata (case name, date, source, ...), stored
            unchanged as provenance["meta"] and never read by the solver;
            JSON values only (strings, numbers, booleans, lists, dicts), so
            the state can be written with write_json

    Returns:
        FlowState with all computed properties including stagnation conditions
        and turbulence scales.

    Raises:
        ValueError: If the inputs are not one of the valid sets: over-specified
            (a valid set plus more inputs; the message names the set and the
            extra inputs) or incomplete (no valid set; the message names what
            is missing for the closest sets and lists all valid sets).
    """

    # capture provenance before unit conversion
    # this records the original inputs exactly as passed by the user
    raw_inputs = {}
    if pres is not None:
        raw_inputs["pres"] = pres
    if temp is not None:
        raw_inputs["temp"] = temp
    if mach is not None:
        raw_inputs["mach"] = mach
    if uvel is not None:
        raw_inputs["uvel"] = uvel
    if pres_stag is not None:
        raw_inputs["pres_stag"] = pres_stag
    if temp_stag is not None:
        raw_inputs["temp_stag"] = temp_stag
    if altitude is not None:
        raw_inputs["altitude"] = altitude
    if re1 is not None:
        raw_inputs["re1"] = re1
    if lref != 1.0:
        raw_inputs["lref"] = lref
    if pr is not None:
        raw_inputs["pr"] = pr
    if notes is not None:
        raw_inputs["notes"] = notes

    # convert tuples to lists for JSON serialization
    provenance_inputs = {}
    for name, value in raw_inputs.items():
        if isinstance(value, tuple):
            provenance_inputs[name] = list(value)
        else:
            provenance_inputs[name] = value

    provenance = {
        "builder": "solve",
        "inputs": provenance_inputs,
    }

    # metadata: stored unchanged as provenance["meta"], never read here; a deep
    # copy, so changing the caller's dict afterwards does not change this state
    if meta is not None:
        provenance["meta"] = copy.deepcopy(meta)

    # parse values with units
    # note: pres, temp, ... are passed as ValueWithUnit, which can be either a float (assumed SI) or a tuple (value, unit)
    pres = _parse_value(pres, convert_pressure)
    temp = _parse_value(temp, convert_temperature)
    pres_stag = _parse_value(pres_stag, convert_pressure)
    temp_stag = _parse_value(temp_stag, convert_temperature)
    altitude = _parse_value(altitude, convert_length)
    uvel = _parse_value(uvel, convert_velocity)
    lref_si = _parse_value(lref, convert_length)

    # collect the flow inputs in SI units (None for the ones not given)
    values = {
        "pres": pres,
        "temp": temp,
        "mach": mach,
        "uvel": uvel,
        "pres_stag": pres_stag,
        "temp_stag": temp_stag,
        "altitude": altitude,
        "re1": re1,
    }

    # find the valid input set made of exactly the inputs given; raises a
    # ValueError naming the extra inputs (over-specified) or the missing ones
    # (incomplete)
    given = set()
    for name, value in values.items():
        if value is not None:
            given.add(name)
    input_set = _find_input_set(frozenset(given))

    # resolve gas string to (PerfectGas, default transport) via registry
    # also sets transport to the gas-matched default if caller did not provide one
    if isinstance(gas, str):
        gas, default_transport = get_gas(gas)
        if transport is None:
            transport = default_transport

    # use perfect gas model as default if no explicit gas model is provided
    if gas is None:
        gas = PerfectGas.air()

    # use Sutherland transport model as default if no explicit transport model is provided
    if transport is None:
        transport = Sutherland.air()

    # call the builder of the input set with its inputs as keywords, the gas
    # and transport models and the options; the atmosphere model only for the
    # builders that use one
    builder_kwargs: dict[str, Any] = {}
    for name in input_set.inputs:
        builder_kwargs[name] = values[name]
    builder_kwargs["gas"] = gas
    builder_kwargs["transport"] = transport
    builder_kwargs["lref"] = lref_si
    builder_kwargs["pr"] = pr
    builder_kwargs["notes"] = notes
    builder_kwargs["provenance"] = provenance
    if input_set.uses_atmosphere:
        builder_kwargs["atm"] = atm

    # compute the flow state
    state = input_set.builder(**builder_kwargs)

    return state


# --------------------------------------------------
# compute full state from mach, pres, temp
# --------------------------------------------------
def from_mach_pres_temp(
    mach: float | None,
    pres: float,
    temp: float,
    gas: PerfectGas,
    transport: TransportModel | None = None,
    lref: float = 1.0,
    pr: float | None = None,
    notes: str | None = None,
    provenance: dict | None = None,
) -> FlowState:
    """
    Solve FlowState from Mach number, pressure, and temperature.

    Args:
        mach: Mach number [-]
        pres: Static pressure [Pa]
        temp: Static temperature [K]
        gas: Gas model
        transport: Optional transport model
        lref: Reference length scale [m] for turbulence scales
        pr: Optional Prandtl number [-]
        notes: Optional notes
        provenance: Optional provenance dict (passed from solve())

    Returns:
        FlowState with computed properties.
    """
    # record the inputs when called directly, then name this builder
    if provenance is None:
        provenance = {"inputs": {"mach": mach, "pres": pres, "temp": temp}}
    provenance["builder"] = "from_mach_pres_temp"

    # build the state from the Mach number (the velocity follows from it)
    state = _build_state(pres, temp, mach, None, gas, transport, pr, lref, notes, provenance)

    return state


# --------------------------------------------------
# compute the state at rest from pres, temp
# --------------------------------------------------
def from_pres_temp(
    pres: float,
    temp: float,
    gas: PerfectGas,
    transport: TransportModel | None = None,
    lref: float = 1.0,
    pr: float | None = None,
    notes: str | None = None,
    provenance: dict | None = None,
) -> FlowState:
    """
    Solve FlowState at rest from pressure and temperature.

    Without a velocity the state has no Mach number, Re1, stagnation
    conditions or turbulence scales; the thermodynamic and transport
    properties are complete.

    Args:
        pres: Static pressure [Pa]
        temp: Static temperature [K]
        gas: Gas model
        transport: Optional transport model
        lref: Reference length scale [m] for turbulence scales
        pr: Optional Prandtl number [-]
        notes: Optional notes
        provenance: Optional provenance dict (passed from solve())

    Returns:
        FlowState with the static properties.
    """
    # record the inputs when called directly, then name this builder
    if provenance is None:
        provenance = {"inputs": {"pres": pres, "temp": temp}}
    provenance["builder"] = "from_pres_temp"

    # build the state without mach or velocity
    state = _build_state(pres, temp, None, None, gas, transport, pr, lref, notes, provenance)

    return state


# --------------------------------------------------
# compute full state from uvel, pres, temp
# --------------------------------------------------
def from_uvel_pres_temp(
    uvel: float,
    pres: float,
    temp: float,
    gas: PerfectGas,
    transport: TransportModel | None = None,
    lref: float = 1.0,
    pr: float | None = None,
    notes: str | None = None,
    provenance: dict | None = None,
) -> FlowState:
    """
    Solve FlowState from velocity, pressure, and temperature.

    The Mach number is uvel / a, with the speed of sound a at the static
    temperature.

    Args:
        uvel: Velocity [m/s]
        pres: Static pressure [Pa]
        temp: Static temperature [K]
        gas: Gas model
        transport: Optional transport model
        lref: Reference length scale [m] for turbulence scales
        pr: Optional Prandtl number [-]
        notes: Optional notes
        provenance: Optional provenance dict (passed from solve())

    Returns:
        FlowState with computed properties.
    """
    # record the inputs when called directly, then name this builder
    if provenance is None:
        provenance = {"inputs": {"uvel": uvel, "pres": pres, "temp": temp}}
    provenance["builder"] = "from_uvel_pres_temp"

    # build the state from the velocity (the Mach number follows from it)
    state = _build_state(pres, temp, None, uvel, gas, transport, pr, lref, notes, provenance)

    return state


# --------------------------------------------------
# compute full state from mach, pres_stag, temp_stag
# --------------------------------------------------
def from_mach_pres_stag_temp_stag(
    mach: float,
    pres_stag: float,
    temp_stag: float,
    gas: PerfectGas,
    transport: TransportModel | None = None,
    lref: float = 1.0,
    pr: float | None = None,
    notes: str | None = None,
    provenance: dict | None = None,
) -> FlowState:
    """
    Solve FlowState from Mach number and stagnation conditions.

    Uses isentropic relations to convert stagnation to static conditions.

    Args:
        mach: Mach number [-]
        pres_stag: Stagnation pressure [Pa]
        temp_stag: Stagnation temperature [K]
        gas: Gas model
        transport: Optional transport model
        lref: Reference length scale [m] for turbulence scales
        pr: Optional Prandtl number [-]
        notes: Optional notes
        provenance: Optional provenance dict (passed from solve())

    Returns:
        FlowState with static properties from isentropic relations.
    """
    # isentropic expansion to static conditions
    gamma = gas.gamma(temp_stag, pres_stag)
    r_gas = gas.r_gas(temp_stag, pres_stag)
    static = stag_to_stat(mach, pres_stag, temp_stag, gamma=gamma, r_gas=r_gas)

    # record the inputs when called directly, then name this builder
    if provenance is None:
        provenance = {"inputs": {"mach": mach, "pres_stag": pres_stag, "temp_stag": temp_stag}}
    provenance["builder"] = "from_mach_pres_stag_temp_stag"

    # build the state from the static conditions
    state = _build_state(
        static.pres, static.temp, mach, None, gas, transport, pr, lref, notes, provenance
    )

    return state


# --------------------------------------------------
# compute full state from altitude, mach
# --------------------------------------------------
def from_mach_altitude_atmosphere(
    altitude: float,
    mach: float,
    gas: PerfectGas,
    transport: TransportModel | None = None,
    atm: str | Callable = "ussa76",
    lref: float = 1.0,
    pr: float | None = None,
    notes: str | None = None,
    provenance: dict | None = None,
) -> FlowState:
    """
    Solve FlowState from altitude and Mach number.

    Args:
        altitude: Geometric altitude [m]
        mach: Mach number [-]
        gas: Gas model
        transport: Optional transport model
        atm: Atmosphere model - "ussa76", "cira86", or callable (default: "ussa76")
        lref: Reference length scale [m] for turbulence scales
        pr: Optional Prandtl number [-]
        notes: Optional notes
        provenance: Optional provenance dict (passed from solve())

    Returns:
        FlowState at the specified altitude and Mach.
    """
    # pressure and temperature of the atmosphere at the altitude
    atm_model, atm_name = _resolve_atmosphere(atm)
    atm_state = atm_model(altitude)

    # record the inputs when called directly, then name this builder
    if provenance is None:
        provenance = {"inputs": {"altitude": altitude, "mach": mach}}
    provenance["builder"] = "from_mach_altitude_atmosphere"

    # build the state from the Mach number (the velocity follows from it)
    state = _build_state(
        atm_state.pres,
        atm_state.temp,
        mach,
        None,
        gas,
        transport,
        pr,
        lref,
        notes,
        provenance,
        altitude=altitude,
        atmosphere_model=atm_name,
    )

    return state


# --------------------------------------------------
# compute full state from altitude, uvel
# --------------------------------------------------
def from_uvel_altitude_atmosphere(
    altitude: float,
    uvel: float,
    gas: PerfectGas,
    transport: TransportModel | None = None,
    atm: str | Callable = "ussa76",
    lref: float = 1.0,
    pr: float | None = None,
    notes: str | None = None,
    provenance: dict | None = None,
) -> FlowState:
    """
    Solve FlowState from altitude and velocity.

    The atmosphere model gives pressure and temperature at the altitude; the
    Mach number is uvel / a, with the speed of sound a of the gas model at
    that temperature.

    Args:
        altitude: Geometric altitude [m]
        uvel: Velocity [m/s]
        gas: Gas model
        transport: Optional transport model
        atm: Atmosphere model - "ussa76", "cira86", or callable (default: "ussa76")
        lref: Reference length scale [m] for turbulence scales
        pr: Optional Prandtl number [-]
        notes: Optional notes
        provenance: Optional provenance dict (passed from solve())

    Returns:
        FlowState at the specified altitude and velocity.
    """
    # pressure and temperature of the atmosphere at the altitude
    atm_model, atm_name = _resolve_atmosphere(atm)
    atm_state = atm_model(altitude)

    # record the inputs when called directly, then name this builder
    if provenance is None:
        provenance = {"inputs": {"altitude": altitude, "uvel": uvel}}
    provenance["builder"] = "from_uvel_altitude_atmosphere"

    # build the state from the velocity (the Mach number follows from it)
    state = _build_state(
        atm_state.pres,
        atm_state.temp,
        None,
        uvel,
        gas,
        transport,
        pr,
        lref,
        notes,
        provenance,
        altitude=altitude,
        atmosphere_model=atm_name,
    )

    return state


# --------------------------------------------------
# solve for pres given re1, temp, mach
# --------------------------------------------------
def from_re1_temp_mach(
    re1: float,
    temp: float,
    mach: float,
    gas: PerfectGas,
    transport: TransportModel,
    pres_bounds: tuple[float, float] = (1.0, 1e7),
    tol: float = 1e-10,
    lref: float = 1.0,
    pr: float | None = None,
    notes: str | None = None,
    provenance: dict | None = None,
) -> FlowState:
    """
    Solve FlowState from target Re1, temperature, and Mach.

    Finds the pressure that yields the target unit Reynolds number.

    Args:
        re1: Target unit Reynolds number [1/m]
        temp: Static temperature [K]
        mach: Mach number [-]
        gas: Gas model
        transport: Transport model (required for Re1)
        pres_bounds: Search range for pressure [Pa]
        tol: Convergence tolerance
        lref: Reference length scale [m] for turbulence scales
        pr: Optional Prandtl number [-]
        notes: Optional notes
        provenance: Optional provenance dict (passed from solve())

    Returns:
        FlowState with pressure solved from target Re1.
    """

    # re1 at one pressure minus the target: zero at the solution
    def residual(pres: float) -> float:
        """Unit Reynolds number at pres minus the target [1/m]."""
        difference = _compute_re1(pres, temp, mach, gas, transport) - re1
        return difference

    # solve for the pressure
    pres = bisect(residual, pres_bounds[0], pres_bounds[1], rel_tol=tol)

    # record the inputs when called directly, then name this builder
    if provenance is None:
        provenance = {"inputs": {"re1": re1, "temp": temp, "mach": mach}}
    provenance["builder"] = "from_re1_temp_mach"

    # build the state at the pressure found
    state = _build_state(pres, temp, mach, None, gas, transport, pr, lref, notes, provenance)

    return state


# --------------------------------------------------
# solve for temp given re1, pres, mach
# --------------------------------------------------
def from_re1_pres_mach(
    re1: float,
    pres: float,
    mach: float,
    gas: PerfectGas,
    transport: TransportModel,
    temp_bounds: tuple[float, float] = (50.0, 5000.0),
    tol: float = 1e-10,
    lref: float = 1.0,
    pr: float | None = None,
    notes: str | None = None,
    provenance: dict | None = None,
) -> FlowState:
    """
    Solve FlowState from target Re1, pressure, and Mach.

    Finds the temperature that yields the target unit Reynolds number.

    Args:
        re1: Target unit Reynolds number [1/m]
        pres: Static pressure [Pa]
        mach: Mach number [-]
        gas: Gas model
        transport: Transport model (required for Re1)
        temp_bounds: Search range for temperature [K]
        tol: Convergence tolerance
        lref: Reference length scale [m] for turbulence scales
        pr: Optional Prandtl number [-]
        notes: Optional notes
        provenance: Optional provenance dict (passed from solve())

    Returns:
        FlowState with temperature solved from target Re1.
    """

    # re1 at one temperature minus the target: zero at the solution
    def residual(temp: float) -> float:
        """Unit Reynolds number at temp minus the target [1/m]."""
        difference = _compute_re1(pres, temp, mach, gas, transport) - re1
        return difference

    # solve for the temperature
    temp = bisect(residual, temp_bounds[0], temp_bounds[1], rel_tol=tol)

    # record the inputs when called directly, then name this builder
    if provenance is None:
        provenance = {"inputs": {"re1": re1, "pres": pres, "mach": mach}}
    provenance["builder"] = "from_re1_pres_mach"

    # build the state at the temperature found
    state = _build_state(pres, temp, mach, None, gas, transport, pr, lref, notes, provenance)

    return state


# --------------------------------------------------
# solve for pres given re1, mach, temp_stag
# --------------------------------------------------
def from_re1_mach_temp_stag(
    re1: float,
    mach: float,
    temp_stag: float,
    gas: PerfectGas,
    transport: TransportModel,
    lref: float = 1.0,
    pr: float | None = None,
    notes: str | None = None,
    provenance: dict | None = None,
) -> FlowState:
    """
    Solve FlowState from target Re1, Mach, and stagnation temperature.

    Converts stagnation temperature to static via isentropic relation,
    then finds the pressure that yields the target unit Reynolds number.

    Args:
        re1: Target unit Reynolds number [1/m]
        mach: Mach number [-]
        temp_stag: Stagnation temperature [K]
        gas: Gas model
        transport: Transport model (required for Re1)
        lref: Reference length scale [m] for turbulence scales
        pr: Optional Prandtl number [-]
        notes: Optional notes
        provenance: Optional provenance dict (passed from solve())

    Returns:
        FlowState with pressure solved from target Re1.
    """
    # convert stagnation temperature to static via isentropic relation
    gamma = gas.gamma(temp_stag, 101325.0)
    temp = temp_stag / (1.0 + 0.5 * (gamma - 1.0) * mach**2)

    if provenance is None:
        provenance = {"inputs": {"re1": re1, "mach": mach, "temp_stag": temp_stag}}

    # delegate to re1+temp+mach solver
    state = from_re1_temp_mach(
        re1, temp, mach, gas, transport, lref=lref, pr=pr, notes=notes, provenance=provenance
    )

    # name this builder: the delegate wrote its own name into the shared provenance
    state.provenance["builder"] = "from_re1_mach_temp_stag"

    return state


# --------------------------------------------------
# solve for mach given re1, pres_stag, temp_stag
# --------------------------------------------------
def from_re1_pres_stag_temp_stag(
    re1: float,
    pres_stag: float,
    temp_stag: float,
    gas: PerfectGas,
    transport: TransportModel,
    mach_bounds: tuple[float, float] | None = None,
    tol: float = 1e-10,
    lref: float = 1.0,
    pr: float | None = None,
    notes: str | None = None,
    provenance: dict | None = None,
) -> FlowState:
    """
    Solve FlowState from target Re1 and stagnation conditions.

    Finds the Mach number that yields the target unit Reynolds number. At
    fixed stagnation conditions re1 rises from zero at low Mach (no velocity),
    peaks, and falls back towards zero at high Mach (the static density and
    temperature drop), so a target below the peak is reached at two Mach
    numbers. By default the solver finds the peak on MACH_SEARCH_RANGE (Mach
    0.01 to 20) and returns the solution on the high-Mach side of it, the
    wind-tunnel case; ``mach_bounds`` searches another range instead, such as
    the low-Mach side.

    Args:
        re1: Target unit Reynolds number [1/m]
        pres_stag: Stagnation pressure [Pa]
        temp_stag: Stagnation temperature [K]
        gas: Gas model
        transport: Transport model (required for Re1)
        mach_bounds: Mach search range [-]; re1 minus the target must change
            sign between its ends. Default None: from the re1 peak to the upper
            end of MACH_SEARCH_RANGE (the high-Mach side).
        tol: Convergence tolerance
        lref: Reference length scale [m] for turbulence scales
        pr: Optional Prandtl number [-]
        notes: Optional notes
        provenance: Optional provenance dict (passed from solve())

    Returns:
        FlowState with Mach solved from target Re1.

    Raises:
        ValueError: If the target is above the largest re1 of the stagnation
            conditions (the message names that peak and its Mach number), or
            is not reached on the search range.
    """
    # cache gas properties (constant for perfect gas at fixed stagnation conditions)
    gamma = gas.gamma(temp_stag, pres_stag)
    r_gas = gas.r_gas(temp_stag, pres_stag)

    # unit Reynolds number at one Mach number, for these stagnation conditions
    def re1_at(mach: float) -> float:
        """Unit Reynolds number [1/m] at mach, from the stagnation conditions."""
        static = stag_to_stat(mach, pres_stag, temp_stag, gamma=gamma, r_gas=r_gas)
        re1_value = _compute_re1(static.pres, static.temp, mach, gas, transport)
        return re1_value

    # re1 at one Mach number minus the target: zero at the solution
    def residual(mach: float) -> float:
        """Unit Reynolds number at mach minus the target [1/m]."""
        difference = re1_at(mach) - re1
        return difference

    # search range: the one given, or the high-Mach side of the re1 peak
    if mach_bounds is None:
        mach_peak, re1_peak = _find_re1_peak(re1_at, MACH_SEARCH_RANGE)

        # check: a target above the peak is reached at no Mach number
        if re1 > re1_peak:
            raise ValueError(
                f"re1 = {re1:.4g} 1/m is above the largest re1 at pres_stag = "
                f"{pres_stag:.6g} Pa and temp_stag = {temp_stag:.6g} K: "
                f"{re1_peak:.4g} 1/m at Mach {mach_peak:.4g}"
            )
        mach_low = mach_peak
        mach_high = MACH_SEARCH_RANGE[1]
    else:
        mach_low, mach_high = mach_bounds

    # check: bisection needs the target between the re1 values at the two ends
    re1_low = re1_at(mach_low)
    re1_high = re1_at(mach_high)
    if not min(re1_low, re1_high) <= re1 <= max(re1_low, re1_high):
        raise ValueError(
            f"re1 = {re1:.4g} 1/m is not reached between Mach {mach_low:.4g} and "
            f"{mach_high:.4g} at pres_stag = {pres_stag:.6g} Pa and temp_stag = "
            f"{temp_stag:.6g} K: re1 runs from {re1_low:.4g} to {re1_high:.4g} 1/m there"
        )

    # solve for the Mach number, then the static state
    mach = bisect(residual, mach_low, mach_high, rel_tol=tol)
    static = stag_to_stat(mach, pres_stag, temp_stag, gamma=gamma, r_gas=r_gas)

    # record the inputs when called directly, then name this builder
    if provenance is None:
        provenance = {"inputs": {"re1": re1, "pres_stag": pres_stag, "temp_stag": temp_stag}}
    provenance["builder"] = "from_re1_pres_stag_temp_stag"

    # build the state at the Mach number found
    state = _build_state(
        static.pres, static.temp, mach, None, gas, transport, pr, lref, notes, provenance
    )

    return state


# --------------------------------------------------
# helper: Mach number of the largest re1 at fixed stagnation conditions
# --------------------------------------------------
def _find_re1_peak(
    re1_at: Callable[[float], float],
    mach_range: tuple[float, float],
) -> tuple[float, float]:
    """
    Mach number and value of the largest re1 on a Mach range.

    A scan on Mach numbers spaced evenly in log(Mach) finds the grid point
    with the largest re1; a golden-section search between its two neighbours
    refines it. The scan keeps the search robust if re1 is not strictly
    unimodal; the refinement assumes one maximum between the neighbours.

    Args:
        re1_at: re1 [1/m] as a function of the Mach number.
        mach_range: Lowest and highest Mach number to search.

    Returns:
        (mach_peak, re1_peak): the Mach number of the largest re1 and that re1.
    """
    # scan: 200 Mach numbers, evenly spaced in log(Mach)
    mach_grid = np.geomspace(mach_range[0], mach_range[1], 200)
    re1_grid = []
    for mach in mach_grid:
        re1_grid.append(re1_at(float(mach)))
    i_best = int(np.argmax(re1_grid))

    # bracket: the neighbours of the best grid point (clamped at the range ends)
    i_low = max(i_best - 1, 0)
    i_high = min(i_best + 1, len(mach_grid) - 1)
    mach_a = float(mach_grid[i_low])
    mach_b = float(mach_grid[i_high])

    # golden-section search: shrink the bracket by 0.618 per step, keeping the
    # interior point with the larger re1; re1 is flat at its peak, so the Mach
    # number is resolved only to about the square root of the double precision
    inv_phi = (math.sqrt(5.0) - 1.0) / 2.0
    mach_c = mach_b - inv_phi * (mach_b - mach_a)
    mach_d = mach_a + inv_phi * (mach_b - mach_a)
    re1_c = re1_at(mach_c)
    re1_d = re1_at(mach_d)
    while (mach_b - mach_a) > 1e-8 * mach_b:
        if re1_c > re1_d:
            mach_b = mach_d
            mach_d = mach_c
            re1_d = re1_c
            mach_c = mach_b - inv_phi * (mach_b - mach_a)
            re1_c = re1_at(mach_c)
        else:
            mach_a = mach_c
            mach_c = mach_d
            re1_c = re1_d
            mach_d = mach_a + inv_phi * (mach_b - mach_a)
            re1_d = re1_at(mach_d)

    # peak: the middle of the final bracket
    mach_peak = 0.5 * (mach_a + mach_b)
    re1_peak = re1_at(mach_peak)

    return mach_peak, re1_peak


# --------------------------------------------------
# solve for altitude given re1, mach
# --------------------------------------------------
def from_mach_re1_atmosphere(
    re1: float,
    mach: float,
    gas: PerfectGas,
    transport: TransportModel,
    atm: str | Callable = "ussa76",
    altitude_bounds: tuple[float, float] = ALTITUDE_SEARCH_RANGE,
    tol: float = 1e-10,
    lref: float = 1.0,
    pr: float | None = None,
    notes: str | None = None,
    provenance: dict | None = None,
) -> FlowState:
    """
    Solve FlowState from Mach and target Re1 using atmosphere model.

    Finds the altitude that yields the target unit Reynolds number.

    Args:
        re1: Target unit Reynolds number [1/m]
        mach: Mach number [-]
        gas: Gas model
        transport: Transport model (required for Re1)
        atm: Atmosphere model - "ussa76", "cira86", or callable (default: "ussa76")
        altitude_bounds: Search range for the geometric altitude [m]
            (default: 0 to 86 km, ALTITUDE_SEARCH_RANGE)
        tol: Convergence tolerance
        lref: Reference length scale [m] for turbulence scales
        pr: Optional Prandtl number [-]
        notes: Optional notes
        provenance: Optional provenance dict (passed from solve())

    Returns:
        FlowState with altitude solved from target Re1.

    Raises:
        ValueError: If the target re1 is not reached within altitude_bounds;
            the message gives the range and the re1 at its ends.
    """
    atm_model, atm_name = _resolve_atmosphere(atm)

    # unit Reynolds number at one altitude of the atmosphere model
    def re1_at(altitude: float) -> float:
        """Unit Reynolds number [1/m] at altitude, from the atmosphere model."""
        atm_state = atm_model(altitude)
        re1_value = _compute_re1(atm_state.pres, atm_state.temp, mach, gas, transport)
        return re1_value

    # re1 at one altitude minus the target: zero at the solution
    def residual(altitude: float) -> float:
        """Unit Reynolds number at altitude minus the target [1/m]."""
        difference = re1_at(altitude) - re1
        return difference

    # check: bisection needs the target between the re1 values at the two ends
    # of the search range (re1 falls with altitude through the whole range)
    z_low, z_high = altitude_bounds
    re1_low = re1_at(z_low)
    re1_high = re1_at(z_high)
    if not min(re1_low, re1_high) <= re1 <= max(re1_low, re1_high):
        raise ValueError(
            f"re1 = {re1:.4g} 1/m at Mach {mach:g} is not reached between "
            f"{z_low / 1000.0:g} and {z_high / 1000.0:g} km (geometric) in the "
            f"{atm_name} atmosphere: re1 runs from {re1_low:.4g} 1/m at "
            f"{z_low / 1000.0:g} km to {re1_high:.4g} 1/m at {z_high / 1000.0:g} km"
        )

    # solve for the altitude, then the atmosphere there
    altitude = bisect(residual, z_low, z_high, rel_tol=tol)
    atm_state = atm_model(altitude)

    # record the inputs when called directly, then name this builder
    if provenance is None:
        provenance = {"inputs": {"re1": re1, "mach": mach}}
    provenance["builder"] = "from_mach_re1_atmosphere"

    # build the state at the altitude found
    state = _build_state(
        atm_state.pres,
        atm_state.temp,
        mach,
        None,
        gas,
        transport,
        pr,
        lref,
        notes,
        provenance,
        altitude=altitude,
        atmosphere_model=atm_name,
    )

    return state


# --------------------------------------------------
# registry: the valid input sets of solve()
# --------------------------------------------------
@dataclass(frozen=True, slots=True)
class InputSet:
    """
    A valid set of solve() inputs and the builder that computes the state.

    Attributes:
        inputs: The solve() inputs of the set, in the order messages name them.
            solve() passes each one to the builder as a keyword argument.
        builder: The function that computes the flow state from the inputs.
        uses_atmosphere: True if the builder takes the atmosphere model ``atm``.
    """

    inputs: tuple[str, ...]
    builder: Callable[..., FlowState]
    uses_atmosphere: bool = False


# every valid input set, one builder each; any other combination of inputs
# raises in solve(), so no input is ever ignored. A new set needs a builder
# whose input arguments have the names of the solve() inputs.
_INPUT_SET_LIST = (
    # static state: at rest, with the Mach number, or with the velocity
    InputSet(("pres", "temp"), from_pres_temp),
    InputSet(("pres", "temp", "mach"), from_mach_pres_temp),
    InputSet(("pres", "temp", "uvel"), from_uvel_pres_temp),
    # stagnation state and Mach number (wind tunnel)
    InputSet(("mach", "pres_stag", "temp_stag"), from_mach_pres_stag_temp_stag),
    # flight: altitude in an atmosphere model, with the Mach number or the velocity
    InputSet(("altitude", "mach"), from_mach_altitude_atmosphere, uses_atmosphere=True),
    InputSet(("altitude", "uvel"), from_uvel_altitude_atmosphere, uses_atmosphere=True),
    # target unit Reynolds number: the builder solves for the quantity not given
    InputSet(("re1", "temp", "mach"), from_re1_temp_mach),
    InputSet(("re1", "pres", "mach"), from_re1_pres_mach),
    InputSet(("re1", "pres_stag", "temp_stag"), from_re1_pres_stag_temp_stag),
    InputSet(("re1", "mach", "temp_stag"), from_re1_mach_temp_stag),
    InputSet(("re1", "mach"), from_mach_re1_atmosphere, uses_atmosphere=True),
)

# lookup by the set of input names (order does not matter)
INPUT_SETS: dict[frozenset[str], InputSet] = {}
for _input_set in _INPUT_SET_LIST:
    INPUT_SETS[frozenset(_input_set.inputs)] = _input_set


# --------------------------------------------------
# helper: find the input set, or explain why there is none
# --------------------------------------------------
def _find_input_set(given: frozenset[str]) -> InputSet:
    """
    Find the valid input set made of exactly the given inputs.

    Args:
        given: Names of the solve() inputs that were given.

    Returns:
        The matching InputSet.

    Raises:
        ValueError: If the inputs contain a valid set plus more inputs
            (over-specified) or contain no valid set (incomplete).
    """
    # look up the exact set
    input_set = INPUT_SETS.get(given)

    # no exact match: over-specified if a valid set lies within the inputs,
    # incomplete otherwise
    if input_set is None:
        largest = _largest_sets_within(given)
        if largest:
            message = _over_specified_message(given, largest)
        else:
            message = _incomplete_message(given)
        raise ValueError(message)

    return input_set


def _ordered(names: frozenset[str] | set[str]) -> list[str]:
    """
    Input names in the order of SOLVE_INPUTS.

    Args:
        names: Names of solve() inputs.

    Returns:
        The names, ordered as in the solve() signature.
    """

    # keep the names given, in the order of the solve() signature
    ordered = []
    for name in SOLVE_INPUTS:
        if name in names:
            ordered.append(name)

    return ordered


def _largest_sets_within(given: frozenset[str]) -> list[InputSet]:
    """
    The valid sets whose inputs were all given, without those inside another.

    Args:
        given: Names of the solve() inputs that were given.

    Returns:
        The largest valid sets within the given inputs, in registry order
        (empty if none lies within them).
    """
    # every valid set whose inputs were all given
    within = []
    for names in INPUT_SETS:
        if names <= given:
            within.append(names)

    # keep a set unless it lies inside another one found (pres + temp inside
    # pres + temp + mach), so the message names the sets the user most likely meant
    largest = []
    for names in within:
        inside_another = False
        for other in within:
            if names < other:
                inside_another = True
                break
        if not inside_another:
            largest.append(INPUT_SETS[names])

    return largest


def _over_specified_message(given: frozenset[str], largest: list[InputSet]) -> str:
    """
    Error message for inputs that contain a valid set plus more inputs.

    Args:
        given: Names of the solve() inputs that were given.
        largest: The largest valid sets within them.

    Returns:
        One line naming the inputs, then one line per valid set with the
        extra inputs given beside it.
    """
    # header: all inputs given
    lines = ["over-specified inputs: " + " + ".join(_ordered(given))]

    # each valid set found, and what was given beyond it
    for input_set in largest:
        extra = given - frozenset(input_set.inputs)
        set_name = " + ".join(input_set.inputs)
        extra_names = ", ".join(_ordered(extra))
        lines.append(f"  {set_name} already set the state; also given: {extra_names}")

    message = "\n".join(lines)

    return message


def _incomplete_message(given: frozenset[str]) -> str:
    """
    Error message for inputs that contain no valid set.

    The closest sets are those that need the fewest inputs removed, and then
    the fewest added.

    Args:
        given: Names of the solve() inputs that were given.

    Returns:
        The inputs given, what is missing (and what to remove) for the closest
        valid sets, and the list of all valid sets.
    """
    # rank every valid set by (inputs to remove, inputs to add); keep the best
    best_rank = None
    closest = []
    for names, input_set in INPUT_SETS.items():
        rank = (len(given - names), len(names - given))
        if best_rank is None or rank < best_rank:
            best_rank = rank
            closest = [input_set]
        elif rank == best_rank:
            closest.append(input_set)

    # header and closest sets (no closest sets when nothing was given)
    if given:
        lines = ["incomplete inputs: " + " + ".join(_ordered(given)), "closest valid sets:"]
        for input_set in closest:
            names = frozenset(input_set.inputs)
            missing = []
            for name in input_set.inputs:
                if name not in given:
                    missing.append(name)
            extra = _ordered(given - names)
            line = "  " + " + ".join(input_set.inputs) + ": missing " + ", ".join(missing)
            if extra:
                line = line + "; remove " + ", ".join(extra)
            lines.append(line)
    else:
        lines = ["no flow inputs given"]

    # all valid sets
    lines.append("valid input sets:")
    for input_set in _INPUT_SET_LIST:
        lines.append("  " + " + ".join(input_set.inputs))

    message = "\n".join(lines)

    return message

"""Recover a complete flow state from HDF5 metadata."""

# --------------------------------------------------
# load necessary modules
# --------------------------------------------------
from __future__ import annotations

import ast
import math
import re
from pathlib import Path

from gas_models.registry import get_gas
from gas_models.thermo import PerfectGas
from gas_models.transport import TransportModel, get_transport_model

from flow_state.core import FlowState
from flow_state.io.hdf5 import read_hdf5_attrs
from flow_state.solvers import solve

# --------------------------------------------------
# attribute names
# --------------------------------------------------

# short attribute name (current or legacy) -> flow-state name
_ALIASES = {
    "alt": "altitude",
    "altitude": "altitude",
    "gas": "gas_model",
    "gas_model": "gas_model",
    "gamma": "gamma",
    "lref": "lref",
    "m": "mach",
    "mach": "mach",
    "mach_inf": "mach",
    "p": "pres",
    "p_inf": "pres",
    "pres": "pres",
    "pres_inf": "pres",
    "p0": "pres_stag",
    "pres_stag": "pres_stag",
    "pr": "pr",
    "r_gas": "r_gas",
    "re1": "re1",
    "rgas": "r_gas",
    "t": "temp",
    "t_inf": "temp",
    "temp": "temp",
    "temp_fs": "temp",
    "temp_inf": "temp",
    "t0": "temp_stag",
    "temp_stag": "temp_stag",
    "transport_model": "transport_model",
    "visc_law": "transport_model",
    "viscosity_law": "transport_model",
}

# flow-state names whose values are numbers (the others are names)
_NUMERIC_FIELDS = {
    "altitude",
    "gamma",
    "lref",
    "mach",
    "pres",
    "pres_stag",
    "pr",
    "r_gas",
    "re1",
    "temp",
    "temp_stag",
}

# input sets of solve() that metadata can give, in order of preference: the
# first complete one is used (a static state before stagnation conditions)
_SOLVER_COMBINATIONS = (
    ("pres", "temp", "mach"),
    ("pres", "temp", "uvel"),
    ("mach", "pres_stag", "temp_stag"),
    ("re1", "temp", "mach"),
    ("re1", "pres", "mach"),
    ("re1", "pres_stag", "temp_stag"),
    ("re1", "mach", "temp_stag"),
    ("altitude", "mach"),
    ("re1", "mach"),
)

# legacy transport names that end in the fluid: suffix -> gas name
_TRANSPORT_FLUID_SUFFIXES = (
    ("_nitrogen", "nitrogen"),
    ("_air", "air"),
    ("_n2", "nitrogen"),
)

# registered gases recognized by the constants a file states (gamma, r_gas)
_REGISTERED_GAS_NAMES = ("air", "nitrogen")

# relative tolerance of that match: a gas constant rounded to 7 significant
# digits (287.0531 for R*/M0 = 287.05307...) still names the gas
_GAS_CONSTANT_REL_TOL = 1e-6


# --------------------------------------------------
# helpers: attribute names and values
# --------------------------------------------------
def _attribute_name(key: str) -> str:
    """
    Extract and normalize an attribute's short name.

    Args:
        key: HDF5 attribute name, plain ("p_inf") or labelled
            ("Freestream pressure [Pa]; p_inf").

    Returns:
        The short name in lower case, with every run of other characters as
        one underscore and none at the ends.
    """

    # a labelled key carries the short name after its ';'
    match = re.search(r";\s*([A-Za-z][A-Za-z0-9_]*)", key)
    if match:
        name = match.group(1)
    else:
        name = key

    # lower case, other characters as underscores
    lowered = name.strip().lower()
    short_name = re.sub(r"[^a-z0-9]+", "_", lowered).strip("_")

    return short_name


def _number(value: object) -> float | None:
    """
    Return a scalar numeric metadata value, including unit-tagged pairs.

    Args:
        value: Attribute value: a number, a (value, unit) pair, or a string
            holding either ("500.0", "(500.0, 'Pa')").

    Returns:
        The value as a float, or None if it is not a finite number (NaN and
        infinities are dropped, given as numbers or as text such as "nan").
    """

    # strings: a Python literal, or else a text that float() may read
    float_text = False
    if isinstance(value, str):
        try:
            value = ast.literal_eval(value)
        except (SyntaxError, ValueError):
            float_text = True

    candidate = None
    if float_text:
        # a text that only float() reads, such as "nan" or "inf"
        try:
            candidate = float(value)
        except ValueError:
            candidate = None
    else:
        # a unit-tagged pair gives its value; a sequence of another length gives nothing
        is_sequence = isinstance(value, (list, tuple))
        if is_sequence and len(value) == 2:
            value = value[0]
            is_sequence = False

        # a real number (a bool is not one)
        is_number = isinstance(value, (int, float)) and not isinstance(value, bool)
        if not is_sequence and is_number:
            candidate = float(value)

    # finite values only: NaN and infinities count as missing
    number = None
    if candidate is not None and math.isfinite(candidate):
        number = candidate

    return number


# --------------------------------------------------
# public API: normalize metadata
# --------------------------------------------------
def normalize_hdf5_attrs(attrs: dict[str, object]) -> dict[str, object]:
    """
    Map current and legacy HDF5 attribute names to flow-state names.

    Args:
        attrs: HDF5 root attributes, name -> value.

    Returns:
        The recognized values under their flow-state names: numbers as
        floats, names (gas, transport model) as lower-case strings. If several
        attributes map to one name, an attribute with exactly that name wins
        over an alias, and among equals the later one.
    """
    normalized: dict[str, object] = {}
    priorities: dict[str, int] = {}

    for original_key, value in attrs.items():
        # the flow-state name of the attribute; unknown attributes are skipped
        short_name = _attribute_name(original_key)
        canonical_name = _ALIASES.get(short_name)
        if canonical_name is None:
            continue

        # the value: a number for numeric fields, a name otherwise (strings
        # and decoded bytes in lower case)
        if canonical_name in _NUMERIC_FIELDS:
            normalized_value: object | None = _number(value)
        elif isinstance(value, bytes):
            normalized_value = value.decode("utf-8").strip().lower()
        elif isinstance(value, str):
            normalized_value = value.strip().lower()
        else:
            normalized_value = None

        # an attribute without a usable value is skipped
        if normalized_value is None:
            continue

        # keep the value unless one of higher priority is already stored
        if short_name == canonical_name:
            priority = 2
        else:
            priority = 1
        if priority >= priorities.get(canonical_name, 0):
            normalized[canonical_name] = normalized_value
            priorities[canonical_name] = priority

    return normalized


# --------------------------------------------------
# helpers: models and inputs from metadata
# --------------------------------------------------
def _is_registered_gas(name: object) -> bool:
    """
    Whether a gas name is one the gas registry knows.

    Args:
        name: A gas name from the metadata (or anything else).

    Returns:
        True for a registered name or alias ("air", "nitrogen", "n2").
    """
    registered = False
    if isinstance(name, str):
        try:
            get_gas(name)
            registered = True
        except ValueError:
            registered = False

    return registered


def _gas_constants(name: str) -> tuple[float, float]:
    """
    gamma and r_gas of a registered gas, from its gas-models preset.

    Args:
        name: A registered gas name.

    Returns:
        (gamma [-], r_gas [J/(kg K)]); a perfect gas's constants do not
        depend on the state they are evaluated at (here 288.15 K, 101325 Pa).
    """
    gas, _ = get_gas(name)
    gamma = gas.gamma(288.15, 101325.0)
    r_gas = gas.r_gas(288.15, 101325.0)

    return gamma, r_gas


def _gas_from_metadata(metadata: dict[str, object]) -> PerfectGas | str | None:
    """
    The gas for solve(), from the normalized metadata.

    Args:
        metadata: Output of normalize_hdf5_attrs.

    Returns:
        If the metadata states gamma and r_gas: the registered gas with those
        constants ("air": 1.4 with R*/M0, "nitrogen": 1.4 with 296.8), else a
        custom PerfectGas with the stated values, named after the metadata's
        gas name. Without both constants: a registered gas name of the
        metadata; else the fluid of a legacy transport name; else the
        metadata's gas name (which solve() then rejects), or None.
    """

    # gas name, gamma and the gas constant (numbers) of the metadata
    gas_name = metadata.get("gas_model")
    gamma = metadata.get("gamma")
    r_gas = metadata.get("r_gas")
    has_gas_constants = isinstance(gamma, float) and isinstance(r_gas, float)

    if has_gas_constants:
        # the stated constants win over the gas name: a registered gas only
        # where they are its constants (to 1e-6), a custom gas otherwise
        registered_name = None
        for name in _REGISTERED_GAS_NAMES:
            known_gamma, known_r_gas = _gas_constants(name)
            same_gamma = math.isclose(gamma, known_gamma, rel_tol=_GAS_CONSTANT_REL_TOL)
            same_r_gas = math.isclose(r_gas, known_r_gas, rel_tol=_GAS_CONSTANT_REL_TOL)
            if same_gamma and same_r_gas:
                registered_name = name
                break

        if registered_name is not None:
            gas = registered_name
        else:
            # a custom perfect gas with the file's values, named after its gas name
            custom_name = "custom"
            if gas_name:
                custom_name = gas_name
            gas = PerfectGas.custom(gamma, r_gas, name=custom_name)
    elif _is_registered_gas(gas_name):
        # a registered gas name is used as it is
        gas = gas_name
    else:
        # a legacy transport name may carry the fluid (sutherland_nitrogen)
        fluid = None
        model_name = metadata.get("transport_model")
        if isinstance(model_name, str):
            _, fluid = _transport_parts(model_name)

        if fluid is not None:
            gas = fluid
        elif isinstance(gas_name, str):
            gas = gas_name
        else:
            gas = None

    return gas


def _transport_parts(model_name: str) -> tuple[str, str | None]:
    """
    Split legacy transport names such as ``sutherland_nitrogen``.

    Args:
        model_name: Transport model name from the metadata.

    Returns:
        (model name without the fluid suffix, fluid), or (model_name, None)
        if the name has no fluid suffix.
    """

    # the first fluid suffix the name ends in
    base_name = model_name
    fluid = None
    for suffix, suffix_fluid in _TRANSPORT_FLUID_SUFFIXES:
        if model_name.endswith(suffix):
            base_name = model_name.removesuffix(suffix)
            fluid = suffix_fluid
            break

    return base_name, fluid


def _transport_from_metadata(
    metadata: dict[str, object],
    gas: PerfectGas | str | None,
) -> TransportModel | None:
    """
    The transport model for solve(), from the normalized metadata.

    Args:
        metadata: Output of normalize_hdf5_attrs.
        gas: The gas found by _gas_from_metadata.

    Returns:
        With a transport model name in the metadata: that model for the
        fluid of a legacy name, else for the gas's fluid, else for air.
        Without one: for a custom gas, the default viscosity of the
        metadata's gas name if it is registered; otherwise None (solve()
        then uses the gas's default).
    """

    # the gas's fluid: a registered gas by name, or a custom gas by the
    # metadata's gas name if that is registered (None: no fluid known)
    file_gas_name = metadata.get("gas_model")
    if isinstance(gas, str):
        gas_fluid = gas
    elif isinstance(gas, PerfectGas) and _is_registered_gas(file_gas_name):
        gas_fluid = file_gas_name
    else:
        gas_fluid = None

    transport = None
    model_name = metadata.get("transport_model")
    if isinstance(model_name, str):
        # a transport model name: the fluid from a legacy name, else the gas's fluid, else air
        base_name, legacy_fluid = _transport_parts(model_name)
        if legacy_fluid:
            fluid = legacy_fluid
        elif gas_fluid is not None:
            fluid = gas_fluid
        else:
            fluid = "air"
        transport = get_transport_model(base_name, fluid=fluid)
    elif isinstance(gas, PerfectGas) and gas_fluid is not None:
        # no model name: a custom gas takes the default viscosity of its gas name
        _, transport = get_gas(gas_fluid)

    return transport


def _solver_inputs(metadata: dict[str, object]) -> dict[str, object]:
    """
    The solve() inputs of the first complete input set in the metadata.

    Args:
        metadata: Output of normalize_hdf5_attrs.

    Returns:
        Input name -> value, for the inputs of that set only.

    Raises:
        ValueError: If no input set is complete; the message lists the
            recognized attributes and the supported sets.
    """

    # the first combination whose inputs are all present
    found = None
    for combination in _SOLVER_COMBINATIONS:
        if all(key in metadata for key in combination):
            found = combination
            break

    # check: no complete combination
    if found is None:
        available = ", ".join(sorted(metadata)) or "none"
        combinations = "; ".join(" + ".join(keys) for keys in _SOLVER_COMBINATIONS)
        raise ValueError(
            "HDF5 metadata does not contain a complete flow-state input combination. "
            f"Recognized attributes: {available}. Supported combinations: {combinations}"
        )

    # the inputs of that combination
    solve_kwargs = {key: metadata[key] for key in found}

    return solve_kwargs


# --------------------------------------------------
# public API: recover a flow state
# --------------------------------------------------
def recover_from_hdf5(path: str | Path) -> FlowState:
    """
    Recover a complete ``FlowState`` from HDF5 root attributes.

    Args:
        path: HDF5 file whose root attributes hold the flow conditions.

    Returns:
        The state solve() computes from the metadata, with the file and its
        attribute names added to the provenance.

    Raises:
        FileNotFoundError: If the file does not exist.
        ValueError: If the file cannot be read, or its metadata holds no
            complete input set.
    """

    # read and normalize the metadata, then pick the solve() inputs
    input_path = Path(path)
    attributes = read_hdf5_attrs(input_path)
    metadata = normalize_hdf5_attrs(attributes)
    solve_kwargs = _solver_inputs(metadata)

    # gas and transport model, where the metadata names them
    gas = _gas_from_metadata(metadata)
    if gas is not None:
        solve_kwargs["gas"] = gas
    transport = _transport_from_metadata(metadata, gas)
    if transport is not None:
        solve_kwargs["transport"] = transport

    # options
    for optional_key in ("lref", "pr"):
        if optional_key in metadata:
            solve_kwargs[optional_key] = metadata[optional_key]

    # solve, and record where the state came from
    state = solve(**solve_kwargs)
    if state.provenance is None:
        state.provenance = {}
    state.provenance["recovered_from"] = str(input_path)
    state.provenance["hdf5_attributes"] = sorted(attributes)

    return state

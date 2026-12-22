"""
Legacy .dat file output for compatibility with existing tools.

Produces the fixed-width aligned format expected by downstream CFD codes.
"""

# --------------------------------------------------
# load necessary modules
# --------------------------------------------------
from __future__ import annotations

import math
from pathlib import Path

from flow_state.core import FlowState
from flow_state.units import PSI_TO_PA


# --------------------------------------------------
# helpers: number formats and missing values
# --------------------------------------------------
def _fmt_shifted(val: float) -> str:
    """
    Format using Fortran-style 0.xxxx exponent notation, right-aligned.

    Standard Python %E gives 1.234E-05; this shifts the mantissa to
    produce 0.1234E-04 to match legacy Fortran output.

    Args:
        val: The value to format.

    Returns:
        The value in 0.xxxxE+yy notation, right-aligned in 30 characters.
    """

    # zero: there is no exponent to shift
    if val == 0.0:
        formatted = f"{0.0:30.16E}"
    else:
        # shift the mantissa one digit right and raise the exponent by one
        mantissa_str, exp_str = f"{val:.16E}".split("E")
        mantissa = float(mantissa_str) / 10.0
        exp = int(exp_str) + 1
        if exp >= 0:
            sign = "+"
        else:
            sign = "-"
        formatted = f"{mantissa:.16f}E{sign}{abs(exp):02d}".rjust(30)

    return formatted


def _fmt_fixed(val: float) -> str:
    """
    Format in the fixed-width value format of the .dat file.

    Args:
        val: The value to format.

    Returns:
        The value with 16 decimals, right-aligned in 30 characters.
    """
    formatted = f"{val:30.16f}"

    return formatted


def _pa_to_psi(pa: float) -> float:
    """
    Convert pascals to psi.

    Args:
        pa: Pressure [Pa].

    Returns:
        Pressure [psi].
    """
    psi = pa / PSI_TO_PA

    return psi


def _value_or(value: float | None, default: float) -> float:
    """
    A state's value, or a default where the state has none.

    Args:
        value: The state's value, or None.
        default: The number written instead of a missing value.

    Returns:
        value, or default if value is None.
    """
    if value is None:
        result = default
    else:
        result = value

    return result


# --------------------------------------------------
# public API: write the .dat file
# --------------------------------------------------
def write_flow_conditions_dat(
    state: FlowState,
    path: str | Path = "flow_conditions.dat",
) -> None:
    """
    Write flow conditions to a legacy .dat file format.

    Produces the aligned label : value [unit] format expected by
    downstream CFD tools that read flow_conditions.dat. A value the state
    does not have is written as 0 (the reference length as 1).

    Args:
        state: FlowState to write.
        path: Output file path. Defaults to "flow_conditions.dat".
    """

    # convert to Path object
    path = Path(path)

    lines: list[str] = []

    # transport model label
    if state.transport_model is None:
        transport_label = "none"
    else:
        transport_label = state.transport_model.model_type

    if "sutherland" in transport_label.lower():
        viscosity_label = "Standard Sutherland Law"
    else:
        viscosity_label = transport_label

    lines.append(f"Viscosity Option               : {viscosity_label}")

    # gas properties
    lines.append(f"Gas constant, Rgas             : {_fmt_fixed(state.r_gas)} [J/(kg K)]")
    lines.append(f"heat capacity (p = const.), cp : {_fmt_fixed(state.cp)} [J/(kg K)]")
    lines.append(f"heat capacity (V = const.), cv : {_fmt_fixed(state.cv)} [J/(kg K)]")
    lines.append(f"heat capacity ratio, gamma     : {_fmt_fixed(state.gamma)} [-]")

    # Prandtl number
    pr = _value_or(state.pr, 0.0)
    lines.append(f"Prandtl number, Pr             : {_fmt_fixed(pr)} [-]")

    # Mach number
    mach = _value_or(state.mach, 0.0)
    lines.append(f"freestream Mach number, M      : {_fmt_fixed(mach)} [-]")

    # stagnation pressure (Pa and psi)
    pres_stag = _value_or(state.pres_stag, 0.0)
    pres_stag_psi = _pa_to_psi(pres_stag)
    lines.append(
        f"stagnation pressure, ptot      : {_fmt_fixed(pres_stag)} / "
        f"{_fmt_fixed(pres_stag_psi)} [Pa]/[psi]"
    )

    # freestream static conditions
    lines.append(f"freestream pressure, pfs       : {_fmt_fixed(state.pres)} [Pa]")
    temp_stag = _value_or(state.temp_stag, 0.0)
    lines.append(f"stagnation temperature, Ttot   : {_fmt_fixed(temp_stag)} [K]")
    lines.append(f"freestream temperature, Tfs    : {_fmt_fixed(state.temp)} [K]")
    dens_stag = _value_or(state.dens_stag, 0.0)
    lines.append(f"stagnation density, rhotot     : {_fmt_fixed(dens_stag)} [kg/m^3]")
    lines.append(f"freestream density, rhofs      : {_fmt_fixed(state.dens)} [kg/m^3]")

    # transport properties
    mu = _value_or(state.mu, 0.0)
    lines.append(f"viscosity, mu                  : {_fmt_fixed(mu)} [kg/(m s)]")
    re1 = _value_or(state.re1, 0.0)
    lines.append(f"unit Reynolds number, re1      : {_fmt_fixed(re1)} [1/m]")

    # 1/sqrt(re1), 0 without a positive re1
    if re1 > 0:
        inv_sqrt_re1 = 1.0 / math.sqrt(re1)
    else:
        inv_sqrt_re1 = 0.0
    lines.append(f"1/sqrt(re1)                    : {_fmt_fixed(inv_sqrt_re1)} [sqrt(m)]")

    # velocity and speed of sound
    uvel = _value_or(state.uvel, 0.0)
    lines.append(f"freestream velocity, Ufs       : {_fmt_fixed(uvel)} [m/s]")
    lines.append(f"freestream speed of sound, cfs : {_fmt_fixed(state.a)} [m/s]")

    # reference scales
    lref = _value_or(state.lref, 1.0)
    lines.append(f"reference length scale, lref   : {_fmt_fixed(lref)} [m]")
    tref = _value_or(state.tref, 0.0)
    lines.append(f"reference time scale, tref     : {_fmt_fixed(tref)} [s]")

    # stagnation enthalpy in MJ/kg
    enth_stag = _value_or(state.enth_stag, 0.0)
    enth_stag_mj = enth_stag / 1.0e6
    lines.append(f"stagnation enthalpy            : {_fmt_fixed(enth_stag_mj)} [MJ/kg]")

    # Kolmogorov scales (Fortran-style scientific notation to match legacy)
    if state.kolmogorov is not None:
        eta_str = _fmt_shifted(state.kolmogorov.eta)
        tau_str = _fmt_shifted(state.kolmogorov.tau)
    else:
        eta_str = f"{0.0:30.16E}"
        tau_str = f"{0.0:30.16E}"
    lines.append(f"kolmogorov length scale        : {eta_str} [m]")
    lines.append(f"kolmogorov time scale          : {tau_str} [s]")

    # gas name, last so that readers that go by line position see the lines
    # above unchanged; readers that go by label take the short name after the
    # comma (gas), which flow-state's recover maps back to the gas model
    lines.append(f"gas model, gas                 : {state.gas_model}")

    # write to file
    with path.open("w") as fobj:
        fobj.write("\n".join(lines))
        fobj.write("\n")

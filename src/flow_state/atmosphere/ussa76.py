"""
US Standard Atmosphere 1976 model.

Provides atmospheric properties (temperature, pressure, density) as a function
of geometric altitude from -5 to 1000 km:

- From -5 to 86 km: the defining model of seven layers in which the
  molecular-scale temperature T_M is linear in geopotential altitude H; the
  geometric altitude is converted to H internally (report eq 18).
- From 86 to 1000 km: kinetic temperature from the closed-form profile of
  report eqs (24)-(32); pressure and density interpolated log-linearly in the
  report's Table I (pp. 68-73), stored in data/ussa76_86_1000km.csv.

Reference:
    US Standard Atmosphere, 1976 (NOAA/NASA/USAF), NOAA-S/T 76-1562.
    Page numbers in the comments are the report's printed page numbers.
"""

# --------------------------------------------------
# load necessary modules
# --------------------------------------------------
from __future__ import annotations

import csv
from importlib import resources
from typing import ClassVar

import numpy as np

from flow_state.atmosphere.altitude import geometric_to_geopotential
from flow_state.atmosphere.core import AtmosphereState, check_altitude_range, match_input_shape
from flow_state.constants import G0, M0_AIR, P0_SEA_LEVEL, R0_EARTH, R_STAR, T0_SEA_LEVEL

# --------------------------------------------------
# USSA76 layer definitions
# table 4, p. 3: base geopotential altitude H_b [m'] and gradient of the
# molecular-scale temperature L_M,b = dT_M/dH [K/m'] of the seven layers
#   0 Troposphere, 1 Tropopause, 2 Stratosphere 1, 3 Stratosphere 2,
#   4 Stratopause, 5 Mesosphere 1, 6 Mesosphere 2
# --------------------------------------------------
_H_BASE = np.array([0.0, 11000.0, 20000.0, 32000.0, 47000.0, 51000.0, 71000.0])
_LAPSE = np.array([-6.5e-3, 0.0, 1.0e-3, 2.8e-3, 0.0, -2.8e-3, -2.0e-3])

# top of the layer model: H_7 = 84.8520 km' (table 4, p. 3) at z = 86 km
_Z_LOWER_TOP = 86000.0

# --------------------------------------------------
# molecular weight ratio M/M0 from 80 to 86 km
# table 8, p. 9 (geometric-altitude half): below 80 km M = M0; between 80 and
# 86 km the kinetic temperature is T = T_M * M/M0 (eq 22, p. 9; p. 10)
# --------------------------------------------------
_Z_TABLE8 = np.arange(80000.0, 86000.1, 500.0)
_M_RATIO_TABLE8 = np.array([
    1.000000, 0.999996, 0.999989, 0.999971, 0.999941, 0.999909, 0.999870,
    0.999829, 0.999786, 0.999741, 0.999694, 0.999641, 0.999579,
])

# --------------------------------------------------
# kinetic temperature from 86 to 1000 km
# table 5, p. 4, and eqs (24)-(32), pp. 10-11; altitudes in m
# --------------------------------------------------
# 86-91 km: isothermal at T_7, eq (25), p. 10
_T7 = 186.8673
_Z7 = 86000.0
# 91-110 km: segment of an ellipse, eq (27), p. 11
_Z8 = 91000.0
_TC = 263.1905
_A_ELLIPSE = -76.3232
_A_SEMI = -19942.9
# 110-120 km: linear, eq (29), p. 11
_Z9 = 110000.0
_T9 = 240.0
_LK9 = 12.0e-3
# 120-1000 km: exponential approach to T_inf, eqs (31)-(32), p. 11
_Z10 = 120000.0
_T10 = 360.0
_T_INF = 1000.0
_LAMBDA = 0.01875e-3

# validity range of the model [m]: Table I runs from -5 to 1000 km (p. 51, p. 73)
_Z_MIN = -5000.0
_Z_MAX = 1000000.0


# --------------------------------------------------
# pre-compute base temperature and pressure for each layer
# --------------------------------------------------
def _layer_base_values() -> tuple[np.ndarray, np.ndarray]:
    """
    Molecular-scale temperature and pressure at the base of each layer.

    Starts from T_M,0 = T0 and P_0 = P0 at H = 0 and steps up through the
    layers with eq (23), p. 10, and eqs (33a)/(33b), p. 12.

    Returns:
        (T_M,b [K], P_b [Pa]) for the seven layers.
    """

    temp_base = [T0_SEA_LEVEL]
    pres_base = [P0_SEA_LEVEL]
    for layer in range(len(_H_BASE) - 1):
        dh = _H_BASE[layer + 1] - _H_BASE[layer]
        t_b = temp_base[layer]
        p_b = pres_base[layer]
        lapse = _LAPSE[layer]
        temp_top = t_b + lapse * dh

        if lapse == 0.0:
            # isothermal layer, eq (33b)
            pres_top = p_b * np.exp(-G0 * M0_AIR * dh / (R_STAR * t_b))
        else:
            # gradient layer, eq (33a)
            pres_top = p_b * (t_b / temp_top) ** (G0 * M0_AIR / (R_STAR * lapse))

        temp_base.append(temp_top)
        pres_base.append(pres_top)

    return np.array(temp_base), np.array(pres_base)


_TM_BASE, _P_BASE = _layer_base_values()


# --------------------------------------------------
# lower atmosphere: -5 to 86 km
# --------------------------------------------------
def _molecular_temperature_and_pressure(h: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """T_M [K] and P [Pa] at geopotential altitudes h [m'] (layer model)."""

    # find the layer containing this altitude (below 0 the first layer extends
    # down to -5 km', as the report allows for eq (33a), p. 12)
    layer = np.searchsorted(_H_BASE, h, side="right") - 1
    layer = np.clip(layer, 0, len(_H_BASE) - 1)
    h_b = _H_BASE[layer]
    t_b = _TM_BASE[layer]
    p_b = _P_BASE[layer]
    lapse = _LAPSE[layer]
    dh = h - h_b

    # temperature, eq (23)
    temp_m = t_b + lapse * dh

    # pressure: isothermal and gradient layers evaluated separately, so that
    # no division by a zero gradient happens
    pres = np.empty_like(h)
    isothermal = lapse == 0.0
    gradient = ~isothermal
    pres[isothermal] = p_b[isothermal] * np.exp(
        -G0 * M0_AIR * dh[isothermal] / (R_STAR * t_b[isothermal])
    )
    exponent = G0 * M0_AIR / (R_STAR * lapse[gradient])
    pres[gradient] = p_b[gradient] * (t_b[gradient] / temp_m[gradient]) ** exponent

    return temp_m, pres


def _lower_atmosphere(z: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Kinetic temperature [K], pressure [Pa] and density [kg/m^3] for z <= 86 km."""

    # geometric to geopotential altitude, eq (18)
    h = geometric_to_geopotential(z)
    temp_m, pres = _molecular_temperature_and_pressure(np.asarray(h, dtype=float))

    # kinetic temperature T = T_M * M/M0 (table 8; 1 below 80 km, where
    # np.interp holds the first table value)
    m_ratio = np.interp(z, _Z_TABLE8, _M_RATIO_AT_NODES)
    temp = temp_m * m_ratio

    # density from ideal gas law, eq (42), p. 15: rho = P M0 / (R* T_M)
    dens = pres * M0_AIR / (R_STAR * temp_m)

    return temp, pres, dens


# --------------------------------------------------
# M/M0 nodes with the 86 km node set by continuity
# --------------------------------------------------
# The report's T_7 = 186.8673 K (eq 25) follows from H_7 = 84852.0 m' (table 4);
# eq (18) places z = 86 km at H = 84852.05 m', where T_M is 0.09 mK lower. The
# last M/M0 node is therefore T_7 / T_M(86 km) = 0.9995795, so that the kinetic
# temperature meets the isothermal layer above 86 km without a step; it agrees
# with the printed 0.999579 (table 8) and 0.9995788 (p. 10) within 1e-6.
_TM_AT_86KM = _molecular_temperature_and_pressure(
    np.array([geometric_to_geopotential(_Z_LOWER_TOP)])
)[0][0]
_M_RATIO_AT_NODES = _M_RATIO_TABLE8.copy()
_M_RATIO_AT_NODES[-1] = _T7 / _TM_AT_86KM


# --------------------------------------------------
# upper atmosphere: 86 to 1000 km
# --------------------------------------------------
def _kinetic_temperature_upper(z: np.ndarray) -> np.ndarray:
    """Kinetic temperature [K] for 86 km <= z <= 1000 km, eqs (24)-(32)."""

    temp = np.empty_like(z)

    # 86-91 km: isothermal, eq (25)
    layer_7 = z < _Z8
    temp[layer_7] = _T7

    # 91-110 km: ellipse, eq (27)
    layer_8 = (z >= _Z8) & (z < _Z9)
    ratio = (z[layer_8] - _Z8) / _A_SEMI
    temp[layer_8] = _TC + _A_ELLIPSE * np.sqrt(1.0 - ratio**2)

    # 110-120 km: linear, eq (29)
    layer_9 = (z >= _Z9) & (z < _Z10)
    temp[layer_9] = _T9 + _LK9 * (z[layer_9] - _Z9)

    # 120-1000 km: exponential, eq (31) with xi from p. 11
    layer_10 = z >= _Z10
    xi = (z[layer_10] - _Z10) * (R0_EARTH + _Z10) / (R0_EARTH + z[layer_10])
    temp[layer_10] = _T_INF - (_T_INF - _T10) * np.exp(-_LAMBDA * xi)

    return temp


def _read_upper_table() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Altitude [m], pressure [Pa] and density [kg/m^3] of Table I, 86-1000 km."""

    # read the packaged CSV (comment lines start with '#')
    table_file = resources.files("flow_state.atmosphere").joinpath("data/ussa76_86_1000km.csv")
    with table_file.open("r", encoding="utf-8") as handle:
        lines = [line for line in handle if not line.startswith("#")]
    rows = list(csv.DictReader(lines))

    # columns as arrays
    z = np.array([float(row["z_m"]) for row in rows])
    pres = np.array([float(row["pres_pa"]) for row in rows])
    dens = np.array([float(row["dens_kg_m3"]) for row in rows])

    return z, pres, dens


# interpolation nodes: ln P and ln rho of Table I; the 86 km node takes the
# lower model's values (equal to the printed row within its rounding), so that
# pressure and density are continuous at 86 km
_Z_TABLE, _P_TABLE, _RHO_TABLE = _read_upper_table()
_, _P_AT_86KM, _RHO_AT_86KM = _lower_atmosphere(np.array([_Z_LOWER_TOP]))
_LN_P_NODES = np.log(_P_TABLE)
_LN_RHO_NODES = np.log(_RHO_TABLE)
_LN_P_NODES[0] = np.log(_P_AT_86KM[0])
_LN_RHO_NODES[0] = np.log(_RHO_AT_86KM[0])


def _upper_atmosphere(z: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Kinetic temperature [K], pressure [Pa] and density [kg/m^3] for z > 86 km."""

    # temperature: closed form
    temp = _kinetic_temperature_upper(z)

    # pressure and density: linear interpolation of their logarithms in z
    pres = np.exp(np.interp(z, _Z_TABLE, _LN_P_NODES))
    dens = np.exp(np.interp(z, _Z_TABLE, _LN_RHO_NODES))

    return temp, pres, dens


# --------------------------------------------------
# USSA76: callable model
# --------------------------------------------------
class USSA76:
    """
    US Standard Atmosphere 1976 model.

    Atmospheric properties as a function of geometric altitude from -5 to
    1000 km. Below 86 km the model is the report's layer model, defined in
    geopotential altitude (converted internally):

    - Troposphere:      0–11 km'   (lapse rate −6.5 K/km')
    - Tropopause:      11–20 km'   (isothermal 216.65 K)
    - Stratosphere 1:  20–32 km'   (lapse rate +1.0 K/km')
    - Stratosphere 2:  32–47 km'   (lapse rate +2.8 K/km')
    - Stratopause:     47–51 km'   (isothermal 270.65 K)
    - Mesosphere 1:    51–71 km'   (lapse rate −2.8 K/km')
    - Mesosphere 2:    71–84.852 km' (lapse rate −2.0 K/km'), i.e. up to z = 86 km

    Between 80 and 86 km the kinetic temperature is T_M * M/M0 (table 8).
    Above 86 km the kinetic temperature follows eqs (24)-(32) and pressure and
    density are interpolated log-linearly in Table I (pp. 68-73).

    Callers with a geopotential altitude convert it first with
    ``flow_state.atmosphere.geopotential_to_geometric``.

    Example:
        >>> from flow_state.atmosphere import USSA76
        >>> model = USSA76()
        >>> state = model(10000)  # 10 km
        >>> print(f"T = {state.temp:.2f} K, p = {state.pres:.0f} Pa")
        >>> states = model(np.linspace(0, 100e3, 101))  # arrays work too

    Notes:
        - Sea level conditions: T = 288.15 K (15°C), p = 101325 Pa
        - Tropopause (H = 11 km', z = 11.019 km): T = 216.65 K (−56.5°C), p ≈ 22632 Pa
        - z = 86 km: T = 186.87 K, p ≈ 0.373 Pa
    """

    # --------------------------------------------------
    # define attributes
    # --------------------------------------------------
    altitude_range: ClassVar[tuple[float, float]] = (_Z_MIN, _Z_MAX)

    # --------------------------------------------------
    # create callable interface for atmosphere model
    # --------------------------------------------------
    def __call__(self, altitude: float | np.ndarray) -> AtmosphereState:
        """
        Compute atmospheric properties at a given geometric altitude.

        Args:
            altitude: Geometric altitude [m], a float or a numpy array.
                Valid range: -5,000 to 1,000,000 m.

        Returns:
            AtmosphereState with altitude, temperature, pressure, and density
            (floats for a float input, arrays of the input's shape otherwise).

        Raises:
            ValueError: If an altitude is outside -5 to 1000 km or not finite.
        """

        # convert to array, then validate inputs
        z = np.asarray(altitude, dtype=float)
        check_altitude_range(z, _Z_MIN, _Z_MAX, "USSA76")

        # evaluate the lower and upper model on their parts of the input
        # (as a flat array, so that a single altitude works like any other)
        z_flat = z.reshape(-1)
        temp = np.empty_like(z_flat)
        pres = np.empty_like(z_flat)
        dens = np.empty_like(z_flat)
        lower = z_flat <= _Z_LOWER_TOP
        upper = ~lower
        temp[lower], pres[lower], dens[lower] = _lower_atmosphere(z_flat[lower])
        temp[upper], pres[upper], dens[upper] = _upper_atmosphere(z_flat[upper])
        temp = temp.reshape(z.shape)
        pres = pres.reshape(z.shape)
        dens = dens.reshape(z.shape)

        # scalar input gives floats
        state = AtmosphereState(
            altitude=match_input_shape(z, altitude),
            temp=match_input_shape(temp, altitude),
            pres=match_input_shape(pres, altitude),
            dens=match_input_shape(dens, altitude),
        )

        return state

"""
CIRA-86 (COSPAR International Reference Atmosphere 1986) model.

Provides atmospheric properties as a function of geometric altitude (0 to
120 km), latitude, and month.

The temperature table below is an approximation of unverified origin: its
values are rounded to 5 K and its source has not been checked against the
published CIRA-86 tables. It is replaced once those tables are available.
Pressure follows from hydrostatic equilibrium of this temperature profile,
integrated to convergence; density from the ideal gas law.

Reference:
    COSPAR International Reference Atmosphere: 1986
    Advances in Space Research, Vol. 10, No. 12, 1990
"""

# --------------------------------------------------
# load necessary modules
# --------------------------------------------------
from __future__ import annotations

from typing import ClassVar

import numpy as np

from flow_state.atmosphere.altitude import gravity
from flow_state.atmosphere.core import AtmosphereState, check_altitude_range, match_input_shape
from flow_state.constants import P0_SEA_LEVEL, R_AIR

# --------------------------------------------------
# CIRA-86 temperature data tables
# T(altitude, latitude, month) for both hemispheres
# Latitudes: -80° to 80° in 20° increments
# Months: January (1) and July (7) as representative extremes
# --------------------------------------------------

# Altitude breakpoints [km] (geometric altitude)
_ALT_KM = [0, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100, 110, 120]

# Temperature profiles [K] for different latitudes and seasons
# Format: _TEMP_DATA[month][latitude] = [T at each altitude in _ALT_KM]
#
# The values are an approximation of unverified origin (rounded to 5 K, not
# checked against the published CIRA-86 tables), to be replaced by those tables.
# Northern and Southern Hemisphere have separate profiles; the Southern
# Hemisphere is NOT a simple mirror of the North. The differences are meant to
# represent:
#   - Antarctic ice sheet (colder surface at high southern latitudes)
#   - Stronger/colder Southern Hemisphere polar vortex in winter
#   - Asymmetric land/ocean distribution

_TEMP_DATA = {
    # --------------------------------------------------
    # January (NH winter / SH summer)
    # --------------------------------------------------
    1: {
        # Southern Hemisphere (summer)
        -80: [255, 215, 210, 225, 255, 288, 280, 255, 228, 218, 212, 278, 425],
        -60: [275, 218, 212, 226, 256, 285, 275, 246, 220, 210, 208, 268, 405],
        -40: [290, 222, 215, 228, 255, 280, 266, 232, 208, 200, 202, 258, 385],
        -20: [298, 227, 218, 230, 254, 274, 257, 222, 198, 193, 198, 248, 368],
        # Equator (symmetric)
        0:   [300, 230, 220, 230, 250, 270, 255, 220, 195, 190, 195, 240, 360],
        # Northern Hemisphere (winter)
        20:  [295, 225, 218, 228, 252, 272, 252, 215, 190, 185, 195, 250, 380],
        40:  [275, 220, 215, 235, 260, 275, 245, 205, 180, 175, 200, 280, 420],
        60:  [255, 215, 210, 245, 270, 270, 235, 195, 170, 165, 210, 320, 480],
        80:  [245, 210, 205, 250, 275, 265, 225, 185, 165, 160, 220, 350, 520],
    },
    # --------------------------------------------------
    # July (NH summer / SH winter)
    # --------------------------------------------------
    7: {
        # Southern Hemisphere (winter — stronger polar vortex than NH)
        -80: [230, 205, 198, 238, 265, 255, 212, 175, 155, 150, 218, 345, 515],
        -60: [248, 210, 205, 238, 263, 260, 225, 185, 162, 157, 210, 318, 478],
        -40: [268, 218, 212, 232, 257, 270, 240, 200, 177, 172, 198, 278, 418],
        -20: [290, 224, 217, 228, 252, 271, 250, 214, 189, 184, 195, 250, 380],
        # Equator (symmetric)
        0:   [300, 230, 220, 230, 250, 270, 255, 220, 195, 190, 195, 240, 360],
        # Northern Hemisphere (summer)
        20:  [300, 228, 218, 230, 255, 275, 258, 222, 198, 192, 198, 245, 365],
        40:  [295, 225, 215, 228, 255, 280, 265, 230, 205, 198, 200, 255, 380],
        60:  [285, 220, 212, 225, 255, 285, 275, 245, 218, 208, 205, 265, 400],
        80:  [280, 218, 210, 222, 252, 288, 280, 255, 228, 215, 210, 275, 420],
    },
}

# Latitude breakpoints for interpolation
_LATS = [-80, -60, -40, -20, 0, 20, 40, 60, 80]

# altitude breakpoints in meters, and the model's altitude range [m]
_Z_NODES = 1000.0 * np.array(_ALT_KM, dtype=float)
_Z_MIN = 0.0
_Z_MAX = 120000.0

# Gauss-Legendre points and weights on [-1, 1] for the pressure integral; the
# integrand is smooth within each 10 km table segment (T linear in z, g from
# eq 17), so 8 points reach round-off (checked in the tests)
_GAUSS_X, _GAUSS_W = np.polynomial.legendre.leggauss(8)


# --------------------------------------------------
# helper: bilinear interpolation for latitude and month
# --------------------------------------------------
def _temperature_profile(lat: float, month: int) -> np.ndarray:
    """
    Temperature [K] at the altitude breakpoints for one latitude and month.

    Args:
        lat: Latitude in degrees (-90 to 90; clamped to the table's -80 to 80)
        month: Month (1-12)

    Returns:
        Temperature in Kelvin at each altitude in _ALT_KM

    Notes:
        Both hemispheres have independent temperature tables. Months between
        January and July are interpolated linearly in the month number:
        weight (month - 1) / 6 towards July for February-June, and
        (13 - month) / 6 for August-December, so the weight changes by 1/6
        from each month to the next, December to January included. Between
        the table altitudes the temperature is linear in z (applied by the
        caller).
    """
    # Clamp latitude to table range
    lat = max(-80.0, min(80.0, lat))

    # Determine which seasonal profiles to use
    # Interpolate between January and July based on month
    if month <= 1:
        month_weight = 0.0  # Pure January
    elif month == 7:
        month_weight = 1.0  # Pure July
    elif month < 7:
        month_weight = (month - 1) / 6.0  # Jan -> Jul
    else:
        month_weight = (13 - month) / 6.0  # Jul -> Jan

    # Get temperature profiles for bounding latitudes
    lat_idx_lo = 0
    for i, lat_val in enumerate(_LATS):
        if lat_val <= lat:
            lat_idx_lo = i

    lat_idx_hi = min(lat_idx_lo + 1, len(_LATS) - 1)
    lat_lo = _LATS[lat_idx_lo]
    lat_hi = _LATS[lat_idx_hi]

    if lat_hi == lat_lo:
        lat_weight = 0.0
    else:
        lat_weight = (lat - lat_lo) / (lat_hi - lat_lo)

    # Interpolate temperature at the altitude breakpoints for each corner
    T_jan_lo = np.array(_TEMP_DATA[1][lat_lo], dtype=float)
    T_jan_hi = np.array(_TEMP_DATA[1][lat_hi], dtype=float)
    T_jul_lo = np.array(_TEMP_DATA[7][lat_lo], dtype=float)
    T_jul_hi = np.array(_TEMP_DATA[7][lat_hi], dtype=float)

    # Bilinear interpolation: latitude then month
    T_jan = T_jan_lo + lat_weight * (T_jan_hi - T_jan_lo)
    T_jul = T_jul_lo + lat_weight * (T_jul_hi - T_jul_lo)
    T = T_jan + month_weight * (T_jul - T_jan)

    return T


# --------------------------------------------------
# helper: pressure from hydrostatic integration
# --------------------------------------------------
def _hydrostatic_integral(z_start: np.ndarray, z_end: np.ndarray, temp_nodes: np.ndarray) -> np.ndarray:
    """
    Integral of g(z) / (R T(z)) dz from z_start to z_end (same table segment).

    Hydrostatic equilibrium dp/dz = -rho g = -p g / (R T) gives
    ln p(z_end) = ln p(z_start) - this integral. Gravity varies with geometric
    altitude per report eq (17); T is linear in z within a table segment.

    Args:
        z_start: Lower limits [m] (array).
        z_end: Upper limits [m] (array, same shape, same segment as z_start).
        temp_nodes: Temperature [K] at the altitude breakpoints.

    Returns:
        The integral (dimensionless), same shape as the limits.
    """

    # Gauss-Legendre points mapped onto each interval (one column per point)
    half_width = 0.5 * (z_end - z_start)
    center = 0.5 * (z_end + z_start)
    z_points = center[..., None] + half_width[..., None] * _GAUSS_X

    # integrand g(z) / (R T(z)) at the points
    temp_points = np.interp(z_points, _Z_NODES, temp_nodes)
    integrand = gravity(z_points) / (R_AIR * temp_points)

    # weighted sum
    integral = half_width * (integrand @ _GAUSS_W)

    return integral


# --------------------------------------------------
# CIRA86: COSPAR International Reference Atmosphere 1986
# --------------------------------------------------
class CIRA86:
    """
    CIRA-86 (COSPAR International Reference Atmosphere 1986) model.

    Temperature, pressure and density versus geometric altitude for a given
    latitude and month:
    - Altitude: 0 to 120 km (geometric), enforced
    - Latitude: -90° to 90° accepted; the table covers -80° to 80° in 20°
      steps (linear interpolation between them), and holds the ±80° profile
      poleward of ±80°
    - Hemispheres: separate Northern and Southern profiles (no mirroring)
    - Months: January and July profiles; other months interpolated linearly
      in the month number between them (December is 1/6 of the way to July)
    - Temperature: linear in altitude between the 10 km table points

    Example:
        >>> from flow_state.atmosphere import CIRA86
        >>> model = CIRA86(latitude=45, month=7)  # 45°N in July
        >>> state = model(20000)  # 20 km
        >>> print(f"T = {state.temp:.2f} K, p = {state.pres:.0f} Pa")

    Notes:
        - The temperature table is an approximation of unverified origin
          (values rounded to 5 K, not checked against the published CIRA-86
          tables); it is to be replaced by those tables
        - Pressure: hydrostatic integration of the temperature profile from
          101325 Pa at sea level (all latitudes and months), with gravity
          decreasing with altitude (US76 eq 17) and Gauss-Legendre quadrature
          converged to round-off
        - Gas constant R*/M0 = 287.0531 J/(kg K) of the US Standard Atmosphere
          1976 at all altitudes: the drop of the mean molecular weight above
          about 90 km is not modeled
    """

    # --------------------------------------------------
    # define attributes
    # --------------------------------------------------
    altitude_range: ClassVar[tuple[float, float]] = (_Z_MIN, _Z_MAX)

    # --------------------------------------------------
    # initialize model with latitude and month
    # --------------------------------------------------
    def __init__(self, latitude: float = 45.0, month: int = 1) -> None:
        """
        Initialize CIRA86 model with latitude and month.

        Args:
            latitude: Latitude in degrees (-90 to 90). Defaults to 45.
            month: Month of year (1-12). Defaults to 1 (January).

        Raises:
            ValueError: If latitude or month is out of range.
        """
        if not -90 <= latitude <= 90:
            raise ValueError(f"Latitude must be between -90 and 90, got {latitude}")
        if not 1 <= month <= 12:
            raise ValueError(f"Month must be between 1 and 12, got {month}")

        self.latitude = latitude
        self.month = month

        # temperature at the altitude breakpoints for this latitude and month
        self._temp_nodes = _temperature_profile(latitude, month)

        # ln p at the breakpoints: integrate segment by segment from sea level
        segment_integrals = _hydrostatic_integral(_Z_NODES[:-1], _Z_NODES[1:], self._temp_nodes)
        self._ln_pres_nodes = np.log(P0_SEA_LEVEL) - np.concatenate(([0.0], np.cumsum(segment_integrals)))

    # --------------------------------------------------
    # create callable interface for atmosphere model
    # --------------------------------------------------
    def __call__(self, altitude: float | np.ndarray) -> AtmosphereState:
        """
        Compute atmospheric properties at a given geometric altitude.

        Args:
            altitude: Geometric altitude [m], a float or a numpy array.
                Valid range: 0 to 120,000 m.

        Returns:
            AtmosphereState with altitude, temperature, pressure, and density
            (floats for a float input, arrays of the input's shape otherwise).

        Raises:
            ValueError: If an altitude is outside 0 to 120 km or not finite.
        """
        # convert to array, then validate inputs
        z = np.asarray(altitude, dtype=float)
        check_altitude_range(z, _Z_MIN, _Z_MAX, "CIRA86")

        # Get temperature from interpolated tables
        temp = np.interp(z, _Z_NODES, self._temp_nodes)

        # Compute pressure via hydrostatic integration: from the breakpoint
        # below each altitude up to the altitude
        segment = np.clip(np.searchsorted(_Z_NODES, z, side="right") - 1, 0, len(_Z_NODES) - 2)
        z_below = _Z_NODES[segment]
        ln_pres = self._ln_pres_nodes[segment] - _hydrostatic_integral(z_below, z, self._temp_nodes)
        pres = np.exp(ln_pres)

        # Density from ideal gas law
        dens = pres / (R_AIR * temp)

        # scalar input gives floats
        state = AtmosphereState(
            altitude=match_input_shape(z, altitude),
            temp=match_input_shape(temp, altitude),
            pres=match_input_shape(pres, altitude),
            dens=match_input_shape(dens, altitude),
        )

        return state

    # --------------------------------------------------
    # set return string representation for debugging
    # --------------------------------------------------
    def __repr__(self) -> str:
        """Return string representation for debugging (e.g. in REPL or logs)."""
        return f"CIRA86(latitude={self.latitude}, month={self.month})"

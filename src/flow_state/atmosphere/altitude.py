"""
Geometric and geopotential altitude, and gravity versus altitude.

The atmosphere models take geometric altitude z (height above sea level in
meters). The U.S. Standard Atmosphere 1976 defines its layers below 86 km in
geopotential altitude H (geopotential meters, m'): the height a unit mass is
lifted through a uniform gravity g0 to gain the same potential energy, report
eqs (15)-(16), p. 8. Because gravity drops with altitude, H < z above sea level
(by 0.8 km at 71 km, 1.1 km at 86 km).

References:
    U.S. Standard Atmosphere, 1976 (NOAA-S/T 76-1562), section 1.2.3, pp. 7-8.
"""

# --------------------------------------------------
# load necessary modules
# --------------------------------------------------
from __future__ import annotations

import numpy as np

from flow_state.atmosphere.core import match_input_shape
from flow_state.constants import G0, R0_EARTH


# --------------------------------------------------
# public API: conversions
# --------------------------------------------------
def geometric_to_geopotential(altitude: float | np.ndarray) -> float | np.ndarray:
    """
    Geopotential altitude H from geometric altitude z, report eq (18), p. 8.

    H = Gamma * r0 * z / (r0 + z), with Gamma = g0 / g0' = 1 m'/m and the
    effective earth radius r0 = 6356766 m.

    Args:
        altitude: Geometric altitude z [m], a float or a numpy array.

    Returns:
        Geopotential altitude H [m'], same type and shape as the input.
    """

    # convert to array, apply eq (18)
    z = np.asarray(altitude, dtype=float)
    h = R0_EARTH * z / (R0_EARTH + z)

    return match_input_shape(h, altitude)


def geopotential_to_geometric(altitude: float | np.ndarray) -> float | np.ndarray:
    """
    Geometric altitude z from geopotential altitude H, report eq (19), p. 8.

    z = r0 * H / (Gamma * r0 - H), with Gamma = 1 m'/m. Use this to call an
    atmosphere model with a geopotential altitude:
    ``USSA76()(geopotential_to_geometric(h))``.

    Args:
        altitude: Geopotential altitude H [m'], a float or a numpy array.

    Returns:
        Geometric altitude z [m], same type and shape as the input.
    """

    # convert to array, apply eq (19)
    h = np.asarray(altitude, dtype=float)
    z = R0_EARTH * h / (R0_EARTH - h)

    return match_input_shape(z, altitude)


def gravity(altitude: float | np.ndarray) -> float | np.ndarray:
    """
    Acceleration of gravity at geometric altitude z, report eq (17), p. 8.

    g = g0 * (r0 / (r0 + z))^2 (inverse-square law with the effective earth
    radius r0, which accounts for the centrifugal acceleration at the latitude
    where g = g0).

    Args:
        altitude: Geometric altitude z [m], a float or a numpy array.

    Returns:
        Acceleration of gravity [m/s^2], same type and shape as the input.
    """

    # convert to array, apply eq (17)
    z = np.asarray(altitude, dtype=float)
    g = G0 * (R0_EARTH / (R0_EARTH + z)) ** 2

    return match_input_shape(g, altitude)

"""Atmosphere core types."""

# --------------------------------------------------
# load necessary modules
# --------------------------------------------------
from __future__ import annotations

from dataclasses import dataclass

import numpy as np


# --------------------------------------------------
# AtmosphereState: result of an atmosphere model call
# --------------------------------------------------
@dataclass(frozen=True)
class AtmosphereState:
    """
    Atmospheric conditions at a given altitude.

    The fields are floats when the model was called with a single altitude, and
    numpy arrays of the same shape when it was called with an array.

    Attributes:
        altitude: Geometric altitude [m]
        temp: Static temperature [K]
        pres: Static pressure [Pa]
        dens: Density [kg/m^3]
    """

    altitude: float | np.ndarray
    temp: float | np.ndarray
    pres: float | np.ndarray
    dens: float | np.ndarray


# --------------------------------------------------
# helper: give scalar inputs scalar results
# --------------------------------------------------
def match_input_shape(result: np.ndarray, original: float | np.ndarray) -> float | np.ndarray:
    """
    Return result as a float when the original input was a scalar.

    The models compute with numpy arrays throughout; a caller who passed one
    altitude gets plain floats back, a caller who passed an array gets arrays.

    Args:
        result: Computed values (numpy array, same shape as the input).
        original: The input the caller passed.

    Returns:
        A float for a scalar input, otherwise the array.
    """

    # a scalar input (Python number or 0-d array) gets a Python float
    if np.ndim(original) == 0:
        matched = float(result)
    else:
        matched = result

    return matched


# --------------------------------------------------
# helper: altitude range check shared by the atmosphere models
# --------------------------------------------------
def check_altitude_range(z: np.ndarray, z_min: float, z_max: float, model_name: str) -> None:
    """
    Raise ValueError naming the valid range if any altitude is outside it.

    Args:
        z: Geometric altitudes [m] (any shape).
        z_min: Lowest valid altitude [m].
        z_max: Highest valid altitude [m].
        model_name: Model name for the message.

    Raises:
        ValueError: If an altitude is not finite or outside [z_min, z_max].
    """

    # NaN and infinities fail the comparisons, so they are checked first
    if not np.all(np.isfinite(z)):
        raise ValueError(f"Altitude must be finite for {model_name}, got {z}")
    if z.size and (z.min() < z_min or z.max() > z_max):
        raise ValueError(
            f"Altitude must be within {z_min:g} to {z_max:g} m (geometric) for {model_name}, "
            f"got values from {z.min():g} to {z.max():g} m"
        )

"""Sutherland viscosity models."""

# --------------------------------------------------
# load necessary modules
# --------------------------------------------------
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import ClassVar


# --------------------------------------------------
# Sutherland: standard Sutherland viscosity law
# --------------------------------------------------
@dataclass(frozen=True)
class Sutherland:
    """
    Standard Sutherland viscosity law for temperature-dependent dynamic viscosity.

    The Sutherland formula is:
        mu(T) = mu_ref * (T / T_ref)^(3/2) * (T_ref + S) / (T + S)

    Attributes:
        mu_ref: Reference viscosity [Pa s]
        T_ref: Reference temperature [K]
        S: Sutherland constant [K]

    Notes:
        - Valid for moderate temperatures (~100 K to ~1900 K for air)
        - At very low temperatures, accuracy degrades (use SutherlandLowTemp)
    """

    # --------------------------------------------------
    # attributes
    # --------------------------------------------------
    mu_ref: float
    T_ref: float
    S: float

    model_type: ClassVar[str] = "sutherland"

    # --------------------------------------------------
    # class methods for standard gases
    #
    # cls is the class itself (Sutherland), passed automatically
    # by @classmethod. Using cls(...) instead of Sutherland(...)
    # so it works correctly with subclasses.
    #
    # the classmethod is a convenient way to create preset models
    # example: Sutherland.air() returns a Sutherland instance for air
    #
    # currently implemented:
    # - air
    # - nitrogen
    # - custom
    # --------------------------------------------------
    @classmethod
    def air(cls) -> Sutherland:
        """Sutherland model for air (mu_ref=1.716e-5 at 273.15 K, S=110.4 K)."""
        return cls(mu_ref=1.716e-5, T_ref=273.15, S=110.4)

    @classmethod
    def nitrogen(cls) -> Sutherland:
        """Sutherland model for nitrogen (mu_ref=1.663e-5 at 273.15 K, S=106.7 K)."""
        return cls(mu_ref=1.663e-5, T_ref=273.15, S=106.7)

    @classmethod
    def custom(
        cls,
        mu_ref: float,
        T_ref: float,
        S: float,
    ) -> Sutherland:
        """Create a custom Sutherland model."""
        return cls(mu_ref=mu_ref, T_ref=T_ref, S=S)

    # --------------------------------------------------
    # methods to compute viscosity
    # --------------------------------------------------

    def mu(self, temp: float) -> float:
        """Dynamic viscosity [Pa s] at temperature temp [K]."""
        if temp <= 0:
            raise ValueError(f"Temperature must be positive, got {temp} K")
        ratio = (temp / self.T_ref) ** 1.5
        factor = (self.T_ref + self.S) / (temp + self.S)
        return self.mu_ref * ratio * factor

    def dmudt(self, temp: float) -> float:
        """Derivative of dynamic viscosity w.r.t. temperature [Pa s / K]."""
        if temp <= 0:
            raise ValueError(f"Temperature must be positive, got {temp} K")
        # d/dT [mu_ref * (T/T_ref)^1.5 * (T_ref + S)/(T + S)]
        c1 = self.mu_ref * (self.T_ref + self.S) / self.T_ref**1.5
        return c1 * temp**0.5 * (0.5 * temp + 1.5 * self.S) / (temp + self.S) ** 2

    def nu(self, temp: float, dens: float) -> float:
        """Kinematic viscosity [m^2/s] at temperature temp [K] and density dens [kg/m^3]."""
        if dens <= 0:
            raise ValueError(f"Density must be positive, got {dens} kg/m^3")
        return self.mu(temp) / dens


# --------------------------------------------------
# SutherlandLowTemp: Sutherland with low-temperature correction
# --------------------------------------------------
@dataclass(frozen=True)
class SutherlandLowTemp:
    """
    Sutherland's law with low-temperature correction.

    For T < T1 (40 K): mu is constant (frozen at T1 value)
    For T1 <= T <= T2 (110.4 K): mu varies linearly with T
    For T > T2: Standard Sutherland's law

    This prevents unphysical viscosity values at very low temperatures
    where Sutherland's law breaks down.

    Continuity at the switch temperatures:
        - At T1, mu is continuous for any c2: the constant branch is the
          linear branch's value at T1. dmu/dT steps from 0 to c2.
        - At T2, mu is continuous when c2 = c1 * sqrt(T2) / (T2 + S), the
          slope of the line through the origin that meets Sutherland's law at
          T2. This is the default: when c2 is not given, it is computed from
          c1, S and T2 (also from user-supplied values of those).
        - With T2 = S (the default), that line is tangent to Sutherland's
          curve at T2 (mu/T is largest at T = S), so dmu/dT is continuous
          at T2 as well. For T2 != S, dmu/dT has a kink at T2.
        - An explicit c2 is used as given, without a warning, even if it
          breaks the continuity of mu at T2.

    The linear branch includes both switch temperatures (T1 <= T <= T2), so
    at exactly T1 and T2, mu() and dmudt() return the linear branch's values:
    dmudt(T1) and dmudt(T2) both return c2.

    Attributes:
        c1: Sutherland coefficient [kg/(m·s·K^0.5)], default 1.458e-6
        c2: Linear coefficient [kg/(m·s·K)], default c1 * sqrt(T2) / (T2 + S)
            (6.9381389247e-8 for the default c1, S and T2)
        S: Sutherland constant [K], default 110.4
        T1: Lower transition temperature [K], default 40.0
        T2: Upper transition temperature [K], default 110.4
    """

    c1: float = 1.458e-6
    c2: float | None = None
    S: float = 110.4
    T1: float = 40.0
    T2: float = 110.4

    model_type: ClassVar[str] = "sutherland_low_temp"

    # --------------------------------------------------
    # default c2 from continuity at T2
    # --------------------------------------------------
    def __post_init__(self) -> None:
        """Compute the default c2 so that mu is continuous at T2."""

        # continuity at T2: c2 * T2 = c1 * T2**1.5 / (T2 + S),
        # so c2 = c1 * sqrt(T2) / (T2 + S); computed from the actual c1, S
        # and T2 rather than stored as a rounded number, so the default stays
        # continuous when a user changes any of the three
        if self.c2 is None:
            c2_continuous = self.c1 * math.sqrt(self.T2) / (self.T2 + self.S)

            # the dataclass is frozen, so the field is set through
            # object.__setattr__ (the standard way inside __post_init__)
            object.__setattr__(self, "c2", c2_continuous)

    # --------------------------------------------------
    # class methods for standard gases
    #
    # cls is the class itself, passed automatically by @classmethod
    #
    # currently implemented:
    # - air
    # --------------------------------------------------
    @classmethod
    def air(cls) -> SutherlandLowTemp:
        """Low-temperature corrected Sutherland model for air."""
        return cls()

    # --------------------------------------------------
    # methods to compute viscosity
    # --------------------------------------------------

    def mu(self, temp: float) -> float:
        """
        Dynamic viscosity at temperature temp.

        At exactly T1 and T2 the linear branch is used (c2 * temp).

        Args:
            temp: Temperature [K].

        Returns:
            Dynamic viscosity [Pa s].

        Raises:
            ValueError: If temp is not positive.
        """
        if temp <= 0:
            raise ValueError(f"Temperature must be positive, got {temp} K")

        if temp < self.T1:
            # Constant below T1
            mu = self.c2 * self.T1
        elif temp <= self.T2:
            # Linear between T1 and T2
            mu = self.c2 * temp
        else:
            # Standard Sutherland above T2
            mu = self.c1 * temp**1.5 / (temp + self.S)

        return mu

    def dmudt(self, temp: float) -> float:
        """
        Derivative of dynamic viscosity with respect to temperature.

        Returns 0 below T1, c2 for T1 <= temp <= T2, and the derivative of
        Sutherland's law above T2. At exactly T1 this is the right-side
        derivative (c2), at exactly T2 the left-side derivative (c2).

        Args:
            temp: Temperature [K].

        Returns:
            dmu/dT [Pa s / K].

        Raises:
            ValueError: If temp is not positive.
        """
        if temp <= 0:
            raise ValueError(f"Temperature must be positive, got {temp} K")

        if temp < self.T1:
            # Constant below T1
            dmudt = 0.0
        elif temp <= self.T2:
            # Linear between T1 and T2
            dmudt = self.c2
        else:
            # Standard Sutherland above T2
            # d/dT [c1 * T^1.5 / (T + S)]
            dmudt = self.c1 * temp**0.5 * (0.5 * temp + 1.5 * self.S) / (temp + self.S) ** 2

        return dmudt

    def nu(self, temp: float, dens: float) -> float:
        """Kinematic viscosity [m^2/s]."""
        if dens <= 0:
            raise ValueError(f"Density must be positive, got {dens} kg/m^3")
        return self.mu(temp) / dens


# --------------------------------------------------
# SutherlandBlended: Sutherland with polynomial blending
# --------------------------------------------------
@dataclass(frozen=True)
class SutherlandBlended:
    """
    Sutherland's law with blended low-temperature correction.

    Uses polynomial blending between 100-130 K for smooth transition:
    - T > 130 K: Standard Sutherland
    - 100 K < T <= 130 K: degree-7 polynomial blend in T/S
    - T <= 100 K: Linear with temperature

    This provides a smoother transition than SutherlandLowTemp.

    Continuity at the switch temperatures:
        - The blend polynomial matches mu and its first three derivatives of
          the line c2 * T at 100 K and of Sutherland's law at 130 K, for the
          line with slope c2 = c1 * sqrt(S) / (2 * S): the line through the
          origin tangent to Sutherland's curve at T = S.
        - This c2 is the default: when c2 is not given, it is computed from
          c1 and S. mu and dmu/dT are then continuous at 100 K and 130 K up to
          the rounding of the stored polynomial coefficients (about 1e-7
          relative).
        - The polynomial coefficients are fixed numbers for c1 = 1.458e-6 and
          S = 110.4; other values of c1 or S break continuity at 100 K and
          130 K.
        - An explicit c2 is used as given, without a warning, even if it
          breaks the continuity at 100 K.

    At exactly 100 K, mu() and dmudt() return the linear branch's values; at
    exactly 130 K, the polynomial's.

    Attributes:
        c1: Sutherland coefficient [kg/(m·s·K^0.5)], default 1.458e-6
        c2: Linear coefficient [kg/(m·s·K)], default c1 * sqrt(S) / (2 * S)
            (6.9381389247e-8 for the default c1 and S)
        S: Sutherland constant [K], default 110.4
    """

    c1: float = 1.458e-6
    c2: float | None = None
    S: float = 110.4

    model_type: ClassVar[str] = "sutherland_blended"

    # --------------------------------------------------
    # blending polynomial coefficients
    #
    # mu = _visc0 * (_a1 * t**7 + _a2 * t**6 + ... + _a7 * t + _a8)
    # with t = T / S: a degree-7 polynomial, so 8 coefficients
    # --------------------------------------------------
    _visc0: float = 7.659704848e-6
    _a1: float = -4.479148053679334e1
    _a2: float = 3.195188079744342e2
    _a3: float = -9.716235566382709e2
    _a4: float = 1.632645086771892e3
    _a5: float = -1.637375578884298e3
    _a6: float = 9.802775658900685e2
    _a7: float = -3.234667180557399e2
    _a8: float = 4.58157988617632e1

    # --------------------------------------------------
    # default c2 from the tangent line
    # --------------------------------------------------
    def __post_init__(self) -> None:
        """Compute the default c2 that the blend polynomial matches at 100 K."""

        # mu / T of Sutherland's law, c1 * sqrt(T) / (T + S), is largest at
        # T = S; the line through the origin with that slope is tangent to
        # Sutherland's curve there, and it is the line the blend polynomial
        # was built to match at 100 K
        if self.c2 is None:
            c2_tangent = self.c1 * math.sqrt(self.S) / (2.0 * self.S)

            # the dataclass is frozen, so the field is set through
            # object.__setattr__ (the standard way inside __post_init__)
            object.__setattr__(self, "c2", c2_tangent)

    # --------------------------------------------------
    # class methods for standard gases
    #
    # cls is the class itself, passed automatically by @classmethod
    #
    # currently implemented:
    # - air
    # --------------------------------------------------
    @classmethod
    def air(cls) -> SutherlandBlended:
        """Blended Sutherland model for air."""
        return cls()

    # --------------------------------------------------
    # methods to compute viscosity
    # --------------------------------------------------

    def mu(self, temp: float) -> float:
        """
        Dynamic viscosity at temperature temp.

        At exactly 100 K the linear branch is used, at exactly 130 K the
        polynomial blend.

        Args:
            temp: Temperature [K].

        Returns:
            Dynamic viscosity [Pa s].

        Raises:
            ValueError: If temp is not positive.
        """
        if temp <= 0:
            raise ValueError(f"Temperature must be positive, got {temp} K")

        if temp > 130.0:
            # Standard Sutherland
            mu = self.c1 * temp**1.5 / (temp + self.S)
        elif temp > 100.0:
            # Polynomial blend
            t_norm = temp / self.S
            visc = (
                self._a1 * t_norm**7
                + self._a2 * t_norm**6
                + self._a3 * t_norm**5
                + self._a4 * t_norm**4
                + self._a5 * t_norm**3
                + self._a6 * t_norm**2
                + self._a7 * t_norm
                + self._a8
            )
            mu = visc * self._visc0
        else:
            # Linear
            mu = self.c2 * temp

        return mu

    def dmudt(self, temp: float) -> float:
        """
        Derivative of dynamic viscosity with respect to temperature.

        At exactly 100 K this is the linear branch's slope c2, at exactly
        130 K the polynomial blend's derivative.

        Args:
            temp: Temperature [K].

        Returns:
            dmu/dT [Pa s / K].

        Raises:
            ValueError: If temp is not positive.
        """
        if temp <= 0:
            raise ValueError(f"Temperature must be positive, got {temp} K")

        if temp > 130.0:
            # Standard Sutherland
            dmudt = self.c1 * temp**0.5 * (0.5 * temp + 1.5 * self.S) / (temp + self.S) ** 2
        elif temp > 100.0:
            # Polynomial blend derivative
            t_norm = temp / self.S
            dvisc_dt_norm = (
                7 * self._a1 * t_norm**6
                + 6 * self._a2 * t_norm**5
                + 5 * self._a3 * t_norm**4
                + 4 * self._a4 * t_norm**3
                + 3 * self._a5 * t_norm**2
                + 2 * self._a6 * t_norm
                + self._a7
            )
            dmudt = dvisc_dt_norm * self._visc0 / self.S
        else:
            # Linear
            dmudt = self.c2

        return dmudt

    def nu(self, temp: float, dens: float) -> float:
        """Kinematic viscosity [m^2/s]."""
        if dens <= 0:
            raise ValueError(f"Density must be positive, got {dens} kg/m^3")
        return self.mu(temp) / dens

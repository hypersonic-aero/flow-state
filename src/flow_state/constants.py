"""
Physical constants adopted by the U.S. Standard Atmosphere, 1976.

Every value is copied from the report (NOAA-S/T 76-1562); the printed page is
given in the comment above it. Code that needs the gas constant of air, the
standard gravity or the earth radius of the geopotential takes it from here, so
the atmosphere models and the gas models use one set of numbers.
"""

# --------------------------------------------------
# gas constants
# --------------------------------------------------

# universal gas constant R* [J/(kmol K)]: table 2, p. 2; text p. 3 (the value of
# the 1962 Standard, kept for consistency with it)
R_STAR = 8.31432e3

# sea-level mean molecular weight of dry air M0 [kg/kmol]: eq (21), p. 9
M0_AIR = 28.9644

# specific gas constant of air R*/M0 [J/(kg K)] (= 287.0531), as used in the
# report's density equation (42), p. 15
R_AIR = R_STAR / M0_AIR

# --------------------------------------------------
# gravity and geopotential
# --------------------------------------------------

# sea-level acceleration of gravity g0 [m/s^2]: table 2, p. 2; text p. 3; the
# geopotential unit g0' has the same number [m^2/(s^2 m')], p. 3
G0 = 9.80665

# effective earth radius r0 [m] used for the geopotential: text p. 4
# (6356.766 km) and p. 8 (6,356,766 m); table 2, p. 2, misprints it as
# 6.356766 x 10^6 km
R0_EARTH = 6356766.0

# --------------------------------------------------
# sea-level reference values
# --------------------------------------------------

# sea-level pressure P0 [Pa]: table 2, p. 2; p. 12; table 10, p. 20
P0_SEA_LEVEL = 101325.0

# sea-level temperature T0 [K]: table 2, p. 2; text p. 4
T0_SEA_LEVEL = 288.15

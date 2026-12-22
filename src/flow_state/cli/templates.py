"""Configuration templates emitted by flow-state CLI commands."""

# --------------------------------------------------
# configuration template
# --------------------------------------------------

# starter flow_config.toml written by `flow-state init`
CONFIG_TEMPLATE = """\
# flow_state configuration file
# =============================
# Edit the values below and run: flow-state run

# Supported units:
#   pressure    : Pa, psi, atm, bar, torr
#   temperature : K, C, F, R (Rankine)
#   length      : m, ft, km, mi
#   velocity    : m/s, ft/s, kts, mph, kph

# Use [value, "unit"] tuples for non-SI units, e.g.:
#   pres_stag = [140, "psi"]
#   altitude = [30000, "ft"]

# --------------------------------------------------
# Input mode: Choose ONE of the following sections
# --------------------------------------------------

# Option 1: Mach + stagnation conditions (wind tunnel)
# mach number [-]
mach = 6.0
# stagnation pressure: [value, "unit"], or a number in Pa (965266.0)
pres_stag = [140, "psi"]
# stagnation temperature [K]
temp_stag = 420

# Option 2: Altitude + Mach (flight conditions)
# geometric altitude above sea level (US Standard Atmosphere 1976 by default)
# altitude = [30000, "ft"]
# mach number [-]
# mach = 0.8

# Option 3: Static conditions
# static pressure [Pa]
# pres = 101325
# static temperature [K]
# temp = 300
# mach number [-]
# mach = 2.0

# Option 4: Altitude + velocity (flight conditions; Mach = uvel / a at that altitude)
# geometric altitude above sea level
# altitude = [25, "km"]
# flight velocity
# uvel = [1800, "m/s"]

# --------------------------------------------------
# Reference length scale (for turbulence scales)
# --------------------------------------------------
# reference length [m]
lref = 1.0

# --------------------------------------------------
# Gas model (optional, default: "air")
# --------------------------------------------------
# calorically perfect air (gamma=1.4, R=287.05)
# gas = "air"
# nitrogen (gamma=1.4, R=296.8, Sutherland nitrogen)
# gas = "n2"

# --------------------------------------------------
# Optional notes
# --------------------------------------------------
# notes = "BAM6QT Mach 6 tunnel conditions"

# --------------------------------------------------
# Optional metadata: a [meta] table with any keys (nested tables and arrays
# too), copied unchanged into the output's provenance and never used by the
# solver. TOML dates are written as ISO 8601 strings ("2026-12-19").
# Keep [meta] at the end: every key after a table header belongs to it.
# --------------------------------------------------
# [meta]
# name of the case
# case = "BAM6QT run 42"
# date of the run (a TOML date, no quotes)
# date = 2026-12-19
# where the conditions come from
# source = "tunnel log"
"""

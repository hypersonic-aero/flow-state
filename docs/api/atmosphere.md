# Atmosphere

The `atmosphere` module provides the atmosphere models used for flight conditions, and the conversion between geometric and geopotential altitude. The theory, constants and data sources are on [Atmosphere Models](../theory/atmosphere-models.md).

```python
from flow_state.atmosphere import USSA76, CIRA86
```

Every model is called with the **geometric altitude** \(z\) in meters, the height above sea level, as a single value or a numpy array. It returns an `AtmosphereState`: floats for a single altitude, arrays of the same shape for an array. An altitude outside the model's range, or one that is not finite, raises a `ValueError` naming the range.

## AtmosphereState

```python
from flow_state.atmosphere import AtmosphereState

AtmosphereState(
    altitude: float | np.ndarray,  # geometric altitude [m]
    temp: float | np.ndarray,      # kinetic temperature [K]
    pres: float | np.ndarray,      # pressure [Pa]
    dens: float | np.ndarray,      # density [kg/m^3]
)
```

A frozen dataclass.

---

## USSA76

US Standard Atmosphere 1976, from −5 to 1000 km geometric altitude (`USSA76.altitude_range = (-5000.0, 1000000.0)`).

```python
from flow_state.atmosphere import USSA76

model = USSA76()
state = model(altitude)   # altitude: geometric [m], float or array
```

- Below 86 km: the layer model of the report in geopotential altitude, with the report's constants.
- From 86 to 1000 km: kinetic temperature from the report's closed-form profile; pressure and density interpolated in the report's Table I.

### Example

```python
import numpy as np

from flow_state.atmosphere import USSA76

model = USSA76()

# sea level and 30 km
sea_level = model(0.0)
print(f"sea level: T = {sea_level.temp:.2f} K, p = {sea_level.pres:.0f} Pa")
z30 = model(30_000.0)
print(f"30 km: T = {z30.temp:.2f} K, p = {z30.pres:.1f} Pa")

# a profile from 0 to 200 km
altitudes = np.linspace(0.0, 200_000.0, 401)
profile = model(altitudes)
print(profile.dens.shape)   # (401,)
```

---

## CIRA86

Latitude- and month-dependent model, from 0 to 120 km geometric altitude (`CIRA86.altitude_range = (0.0, 120000.0)`).

!!! warning "Temperature table of unverified origin"
    The model's temperature table is an approximation of unverified origin (values rounded to 5 K, not checked against the published CIRA-86 tables). Use it for trends with latitude and season, not as reference values. See [Atmosphere Models](../theory/atmosphere-models.md#cira86).

```python
from flow_state.atmosphere import CIRA86

model = CIRA86(latitude=45.0, month=1)
state = model(altitude)   # altitude: geometric [m], float or array
```

**Parameters:**

- `latitude`: Latitude in degrees, −90 to 90 (north positive). The table has rows every 20° from −80° to 80°, interpolated linearly; poleward of ±80° the ±80° profile is used.
- `month`: Month of the year, 1 (January) to 12 (December). January and July profiles are tabulated; the weight towards July changes by 1/6 from each month to the next, December to January included.

### Example

```python
from flow_state.atmosphere import CIRA86

winter_polar = CIRA86(latitude=70, month=1)
summer_equatorial = CIRA86(latitude=0, month=7)

z = 50_000.0
print(f"70°N, January: T = {winter_polar(z).temp:.1f} K")
print(f"equator, July: T = {summer_equatorial(z).temp:.1f} K")
```

---

## Geometric and Geopotential Altitude

The US Standard Atmosphere defines its layers below 86 km in geopotential altitude \(H\). Three functions convert between the two altitudes and give the acceleration of gravity (eqs 17–19 of the report); all take a float or an array:

```python
from flow_state.atmosphere import (
    geometric_to_geopotential,
    geopotential_to_geometric,
    gravity,
)

h = geometric_to_geopotential(71_000.0)   # 70_215.7 m' (eq 18; Table I, p. 67: 70216)
z = geopotential_to_geometric(h)          # 71_000.0 m  (eq 19)
g = gravity(71_000.0)                     # 9.5912 m/s^2 = g0 (r0 / (r0 + z))^2 (eq 17)
```

A caller with a geopotential altitude evaluates a model at `geopotential_to_geometric(H)`.

---

## Registry

Get an atmosphere model by name:

```python
from flow_state.atmosphere import available_atmosphere_models, get_atmosphere_model

get_atmosphere_model(name: str, **kwargs) -> USSA76 | CIRA86
available_atmosphere_models()   # ["ussa76", "cira86"]
```

**Parameters:**

- `name`: Model name, `"ussa76"` or `"cira86"` (case-insensitive)
- `**kwargs`: Passed to the model, e.g. `latitude=35, month=7` for CIRA86

| Name | Model |
|------|-------|
| `"ussa76"` | US Standard Atmosphere 1976 |
| `"cira86"` | CIRA86 (default: 45°N, January) |

---

## Custom Atmosphere Models

`solve()` accepts any callable that takes a geometric altitude [m] and returns an `AtmosphereState`:

```python
import math

from flow_state import solve
from flow_state.atmosphere import AtmosphereState
from flow_state.constants import R_AIR

def isothermal_atmosphere(altitude: float) -> AtmosphereState:
    """Isothermal atmosphere with a 7.4 km scale height, for testing."""
    temp = 250.0
    pres = 101325.0 * math.exp(-altitude / 7400.0)
    dens = pres / (R_AIR * temp)
    return AtmosphereState(altitude=altitude, temp=temp, pres=pres, dens=dens)

state = solve(mach=7.0, altitude=30_000, atm=isothermal_atmosphere)
```

`solve()` uses the atmosphere's pressure and temperature; the flow state's density follows from the gas model. For `re1 + mach`, the model must cover the search range from 0 to 86 km.

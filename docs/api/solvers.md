# Solvers

`solve()` is the main entry point: it takes the quantities you know and computes the complete flow state. Behind it is one builder function per valid set of inputs; the builders can also be called directly.

## solve

```python
from flow_state import solve

solve(
    *,
    gas: PerfectGas | str | None = None,
    transport: TransportModel | None = None,
    pres: float | tuple | None = None,
    temp: float | tuple | None = None,
    mach: float | None = None,
    uvel: float | tuple | None = None,
    pres_stag: float | tuple | None = None,
    temp_stag: float | tuple | None = None,
    altitude: float | tuple | None = None,
    atm: str | Callable = "ussa76",
    re1: float | None = None,
    lref: float | tuple = 1.0,
    pr: float | None = None,
    notes: str | None = None,
    meta: dict | None = None,
) -> FlowState
```

All arguments are keyword-only.

**Flow inputs** (give exactly one of the [input sets](#input-sets)):

- `pres`: Static pressure [Pa] or `(value, "unit")`
- `temp`: Static temperature [K] or `(value, "unit")`
- `mach`: Mach number [-]
- `uvel`: Velocity [m/s] or `(value, "unit")`
- `pres_stag`: Stagnation pressure [Pa] or `(value, "unit")`
- `temp_stag`: Stagnation temperature [K] or `(value, "unit")`
- `altitude`: Geometric altitude above sea level [m] or `(value, "unit")`
- `re1`: Unit Reynolds number [1/m]

**Models and options:**

- `gas`: Gas model: a `PerfectGas`, or a name (`"air"`, `"n2"`); default air, \(R = R^*/\mathcal{M}_0 = 287.0531\) J/(kg·K) and \(\gamma = 1.4\)
- `transport`: Viscosity model; default Sutherland for the gas
- `atm`: Atmosphere model for the sets with `altitude` or `re1 + mach`: `"ussa76"` (default), `"cira86"`, an instance such as `CIRA86(latitude=35, month=7)` of [atmosphere-models](https://hypersonic-aero.github.io/atmosphere-models), or any callable (see [Custom Atmosphere Models](#custom-atmosphere-models))
- `lref`: Reference length for the turbulence scales [m] or `(value, "unit")`
- `pr`: Prandtl number (default 0.71)
- `notes`: Free text stored with the state
- `meta`: Metadata (case name, date, source, ...) stored unchanged as `provenance["meta"]` and never read by the solver; JSON values only (strings, numbers, booleans, lists, dicts), so the state can be written with `write_json`

**Returns:** `FlowState`

**Raises:** `ValueError` if the flow inputs are not exactly one valid set, or if a target `re1` cannot be reached (see below).

### Units

Dimensional inputs take a number in SI units or a `(value, "unit")` tuple:

```python
state = solve(mach=6, pres_stag=(140, "psi"), temp_stag=420)
state = solve(altitude=(30000, "ft"), mach=0.8)
state = solve(altitude=(25, "km"), uvel=(3500, "kts"))
```

| Quantity | Units |
|----------|-------|
| Pressure | Pa, psi, atm, bar, torr |
| Temperature | K, C, F, R (Rankine) |
| Length, altitude | m, ft, km, mi |
| Velocity | m/s, ft/s, kts (knots), mph, kph (km/h) |

## Input Sets

The flow inputs given must be exactly one of these sets. Every input given is used; none is ignored.

| Inputs | Builder | What is solved |
|--------|---------|----------------|
| `pres`, `temp` | `from_pres_temp` | state at rest (no velocity, so no Mach number, Re1 or stagnation values) |
| `pres`, `temp`, `mach` | `from_mach_pres_temp` | direct |
| `pres`, `temp`, `uvel` | `from_uvel_pres_temp` | Mach number \(= u / a(T)\) |
| `mach`, `pres_stag`, `temp_stag` | `from_mach_pres_stag_temp_stag` | static state from the isentropic relations |
| `altitude`, `mach` | `from_mach_altitude_atmosphere` | \(p\), \(T\) from the atmosphere model |
| `altitude`, `uvel` | `from_uvel_altitude_atmosphere` | \(p\), \(T\) from the atmosphere model, Mach number \(= u / a(T)\) |
| `re1`, `temp`, `mach` | `from_re1_temp_mach` | pressure |
| `re1`, `pres`, `mach` | `from_re1_pres_mach` | temperature |
| `re1`, `mach`, `temp_stag` | `from_re1_mach_temp_stag` | pressure (static temperature from the isentropic relation) |
| `re1`, `pres_stag`, `temp_stag` | `from_re1_pres_stag_temp_stag` | Mach number (high-Mach side, see below) |
| `re1`, `mach` | `from_mach_re1_atmosphere` | geometric altitude, 0 to 86 km |

`provenance["builder"]` of the returned state names the builder used, and `provenance["inputs"]` the inputs exactly as given.

### Errors

Any other combination raises a `ValueError` with one of two messages.

**Over-specified:** the inputs contain a valid set and more. The message names each complete set found and the inputs given beyond it:

```text
over-specified inputs: pres + temp + mach + altitude
  pres + temp + mach already set the state; also given: altitude
  altitude + mach already set the state; also given: pres, temp
```

**Incomplete:** the inputs contain no valid set. The message names what the closest sets miss (and what to remove, for inputs that do not fit together), then lists all valid sets:

```text
incomplete inputs: altitude
closest valid sets:
  altitude + mach: missing mach
  altitude + uvel: missing uvel
valid input sets:
  pres + temp
  pres + temp + mach
  ...
```

With no flow inputs at all, the message is `no flow inputs given`, followed by the list.

### Target Unit Reynolds Number

The `re1` sets find the missing quantity by bisection.

- **`re1 + mach`** searches the geometric altitude from 0 to 86 km (`ALTITUDE_SEARCH_RANGE`). If the target is outside the values at the two ends, the error gives the range and the `re1` at its ends:

    ```text
    re1 = 500 1/m at Mach 8 is not reached between 0 and 86 km (geometric) in the ussa76
    atmosphere: re1 runs from 1.864e+08 1/m at 0 km to 1218 1/m at 86 km
    ```

- **`re1 + pres_stag + temp_stag`**: at fixed stagnation conditions `re1` rises from zero at low Mach (no velocity), peaks, and falls back towards zero at high Mach (the static density and temperature drop). A target below the peak is reached at two Mach numbers. The solver finds the peak on Mach 0.01 to 20 (`MACH_SEARCH_RANGE`) and returns the solution on the **high-Mach side**. A target above the peak raises an error naming the peak `re1` and its Mach number. For the low-Mach solution, call the builder with a Mach range below the peak:

    ```python
    from flow_state import from_re1_pres_stag_temp_stag
    from gas_models.thermo import PerfectGas
    from gas_models.transport import Sutherland

    state = from_re1_pres_stag_temp_stag(
        5e6, 1e6, 450.0, PerfectGas.air(), Sutherland.air(), mach_bounds=(0.01, 1.0)
    )
    ```

    `mach_bounds` must bracket the solution: `re1` minus the target has to change sign between its ends.

### Examples

```python
from flow_state import solve

# static state and Mach number
state = solve(mach=7.0, pres=1000.0, temp=200.0)

# flight: geometric altitude and Mach number or velocity (US Standard Atmosphere 1976)
state = solve(mach=7.0, altitude=30_000)
state = solve(uvel=2100.0, altitude=30_000)

# wind tunnel: Mach number and stagnation conditions
state = solve(mach=6.0, pres_stag=(140, "psi"), temp_stag=420)

# target unit Reynolds number at a static temperature
state = solve(mach=6.0, re1=10e6, temp=60.0)

# metadata carried into the output
state = solve(mach=6.0, pres_stag=(140, "psi"), temp_stag=420,
              meta={"case": "BAM6QT run 42", "date": "2026-12-19"})
```

### Custom Atmosphere Models

`solve()` accepts any callable that takes a geometric altitude [m] and returns an `AtmosphereState` of [atmosphere-models](https://hypersonic-aero.github.io/atmosphere-models):

```python
import math

from atmosphere_models import AtmosphereState
from gas_models.constants import R_AIR

from flow_state import solve


def isothermal_atmosphere(altitude: float) -> AtmosphereState:
    """Isothermal atmosphere with a 7.4 km scale height, for testing."""
    temp = 250.0
    pres = 101325.0 * math.exp(-altitude / 7400.0)
    dens = pres / (R_AIR * temp)
    return AtmosphereState(altitude=altitude, temp=temp, pres=pres, dens=dens)


state = solve(mach=7.0, altitude=30_000, atm=isothermal_atmosphere)
```

`solve()` uses the atmosphere's pressure and temperature; the flow state's density follows from the gas model. For `re1 + mach`, the model must cover the search range from 0 to 86 km.

## Builders

Each builder takes its inputs in SI units, followed by the gas model and the options of `solve()`:

```python
from gas_models.thermo import PerfectGas

from flow_state import from_mach_altitude_atmosphere

state = from_mach_altitude_atmosphere(25_000.0, 6.0, PerfectGas.air())
```

| Builder | Leading arguments | Extra options |
|---------|-------------------|---------------|
| `from_pres_temp` | `pres, temp` | |
| `from_mach_pres_temp` | `mach, pres, temp` | |
| `from_uvel_pres_temp` | `uvel, pres, temp` | |
| `from_mach_pres_stag_temp_stag` | `mach, pres_stag, temp_stag` | |
| `from_mach_altitude_atmosphere` | `altitude, mach` | `atm` |
| `from_uvel_altitude_atmosphere` | `altitude, uvel` | `atm` |
| `from_re1_temp_mach` | `re1, temp, mach` | `pres_bounds`, `tol` |
| `from_re1_pres_mach` | `re1, pres, mach` | `temp_bounds`, `tol` |
| `from_re1_mach_temp_stag` | `re1, mach, temp_stag` | |
| `from_re1_pres_stag_temp_stag` | `re1, pres_stag, temp_stag` | `mach_bounds`, `tol` |
| `from_mach_re1_atmosphere` | `re1, mach` | `atm`, `altitude_bounds`, `tol` |

All builders then take `gas`, `transport`, `lref`, `pr`, `notes` and `provenance`. `solve()` finds the builder in the registry `flow_state.solvers.INPUT_SETS`, which maps each set of input names to its builder.

---

## Isentropic Relations

Low-level functions for isentropic flow calculations.

```python
from flow_state import isentropic
```

### Temperature Ratio

```python
isentropic.temperature_ratio(mach: float, gamma: float = 1.4) -> float
```

Returns the static-to-stagnation ratio $T / T_0 = \left(1 + \frac{\gamma - 1}{2} M^2\right)^{-1}$

### Pressure Ratio

```python
isentropic.pressure_ratio(mach: float, gamma: float = 1.4) -> float
```

Returns $p / p_0 = \left(1 + \frac{\gamma - 1}{2} M^2\right)^{-\gamma/(\gamma-1)}$

### Density Ratio

```python
isentropic.density_ratio(mach: float, gamma: float = 1.4) -> float
```

Returns $\rho / \rho_0 = \left(1 + \frac{\gamma - 1}{2} M^2\right)^{-1/(\gamma-1)}$

### Static and Stagnation States

```python
isentropic.stag_to_stat(mach, pres_stag, temp_stag, gamma=1.4, r_gas=R_AIR) -> StaticState
isentropic.stat_to_stag(mach, pres, temp, gamma=1.4, r_gas=R_AIR) -> StagnationState
```

Convert between static and stagnation pressure, temperature and density. The default gas constant is that of air, \(R^*/\mathcal{M}_0 = 287.0531\) J/(kg·K) (`R_AIR` of [gas-models](https://hypersonic-aero.github.io/gas-models): `gas_models.constants.R_AIR`).

### Example

```python
from flow_state import isentropic

M = 7.0
gamma = 1.4

T_over_T0 = isentropic.temperature_ratio(M, gamma)
p_over_p0 = isentropic.pressure_ratio(M, gamma)
rho_over_rho0 = isentropic.density_ratio(M, gamma)

print(f"T/T0 = {T_over_T0:.4f}")   # 0.0926 (T0/T = 10.80)
print(f"p/p0 = {p_over_p0:.4e}")   # 2.4156e-04 (p0/p = 4140)
```

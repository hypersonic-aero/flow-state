# Basic Usage

## The `solve()` Function

The main entry point is `solve()`: give it the quantities you know, as one of the input sets below, and it computes the rest.

```python
from flow_state import solve
```

### Input Sets

| Use | Inputs |
|-----|--------|
| Wind tunnel | `mach`, `pres_stag`, `temp_stag` |
| Flight | `altitude`, `mach` or `altitude`, `uvel` (geometric altitude; atmosphere `atm`, default US Standard Atmosphere 1976) |
| Static state | `pres`, `temp` with `mach` or `uvel`, or alone for a state at rest |
| Target unit Reynolds number | `re1` with `temp` + `mach`, `pres` + `mach`, `mach` + `temp_stag`, `pres_stag` + `temp_stag`, or `mach` alone (solves for the altitude) |

The inputs given must be exactly one set: extra inputs (over-specified) or missing ones (incomplete) raise a `ValueError` that names them. See [Solvers](../api/solvers.md#input-sets) for the full table and [Examples](../examples.md) for concrete usage.

### Unit Support

Dimensional inputs accept `(value, "unit")` tuples:

```python
state = solve(mach=6, pres_stag=(140, "psi"), temp_stag=420)
state = solve(mach=7, altitude=(100000, "ft"), atm="ussa76")
state = solve(uvel=(3500, "kts"), altitude=(25, "km"))
```

| Quantity | Units |
|----------|-------|
| Pressure | Pa, psi, atm, bar, torr |
| Temperature | K, C, F, R |
| Length | m, ft, km, mi |
| Velocity | m/s, ft/s, kts, mph, kph |

## The FlowState Object

`solve()` returns a `FlowState`, a dataclass with all computed properties:

```python
state = solve(mach=6.0, pres_stag=(140, "psi"), temp_stag=420)

state.mach       # Mach number
state.pres       # Static pressure [Pa]
state.temp       # Static temperature [K]
state.dens       # Density [kg/m³]
state.uvel       # Velocity [m/s]
state.re1        # Unit Reynolds number [1/m]
state.pres_stag  # Stagnation pressure [Pa]
state.temp_stag  # Stagnation temperature [K]
```

Print a formatted summary:

```python
print(state)
```

See [API Reference](../api/core.md) for the complete list of properties.

## Gas and Transport Models

By default, `solve()` uses air with Sutherland viscosity. Air is a perfect gas with \(\gamma = 1.4\) and \(R = R^*/\mathcal{M}_0 = 287.0531\) J/(kg·K), the gas constant of the US Standard Atmosphere 1976, so a flight state's density matches the atmosphere's below 80 km. Use the `gas` parameter for other gases:

```python
state = solve(mach=10, pres_stag=(1800, "psi"), temp_stag=1000, gas="n2")
```

See [Gas Models](https://hypersonic-aero.github.io/gas-models/theory/gas-models/) in the gas-models documentation for available models and temperature ranges.

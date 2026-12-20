# FlowState

`FlowState` is the dataclass that holds a complete compressible flow state, in SI units. `solve()` and every builder return one.

```python
from flow_state import FlowState
```

## Fields

### Models

| Field | Type | Description |
|-------|------|-------------|
| `gas_model` | `str` | Gas model name (`"air"`, `"nitrogen"`, ...) |
| `transport_model` | `TransportSpec \| None` | Viscosity model and its parameters |

### Static Conditions

| Field | Type | Description |
|-------|------|-------------|
| `pres` | `float` | Static pressure [Pa] |
| `temp` | `float` | Static temperature [K] |
| `dens` | `float` | Density [kg/m³], from the gas model's equation of state |
| `a` | `float` | Speed of sound [m/s] |

### Flow Kinematics

| Field | Type | Description |
|-------|------|-------------|
| `mach` | `float \| None` | Mach number (None for a state at rest) |
| `uvel` | `float \| None` | Velocity [m/s] (None for a state at rest) |

### Gas and Transport Properties

| Field | Type | Description |
|-------|------|-------------|
| `cp`, `cv` | `float` | Specific heats [J/(kg·K)] |
| `gamma` | `float` | Ratio of specific heats |
| `r_gas` | `float` | Specific gas constant [J/(kg·K)]; air: \(R^*/\mathcal{M}_0 = 287.0531\) |
| `mu` | `float \| None` | Dynamic viscosity [Pa·s] |
| `nu` | `float \| None` | Kinematic viscosity [m²/s] |
| `pr` | `float \| None` | Prandtl number |
| `re1` | `float \| None` | Unit Reynolds number [1/m] |

### Stagnation Conditions

| Field | Type | Description |
|-------|------|-------------|
| `pres_stag` | `float \| None` | Stagnation pressure [Pa] |
| `temp_stag` | `float \| None` | Stagnation temperature [K] |
| `dens_stag` | `float \| None` | Stagnation density [kg/m³] |
| `enth_stag` | `float \| None` | Stagnation enthalpy [J/kg] |

### Reference and Turbulence Scales

| Field | Type | Description |
|-------|------|-------------|
| `lref` | `float` | Reference length [m] |
| `tref` | `float \| None` | Reference time \(l_\text{ref} / u\) [s] |
| `kolmogorov` | `KolmogorovScales \| None` | Kolmogorov length, time and velocity scales |
| `taylor` | `TaylorScales \| None` | Taylor microscale and its Reynolds number |

### Atmosphere and Metadata

| Field | Type | Description |
|-------|------|-------------|
| `altitude` | `float \| None` | Geometric altitude above sea level [m], for states from an atmosphere model |
| `atmosphere_model` | `str \| None` | Name of the atmosphere model used |
| `notes` | `str \| None` | Free text |
| `provenance` | `dict \| None` | How the state was computed (below) |

### Provenance

`provenance` records how the state was made:

- `builder`: the builder used, e.g. `"from_mach_pres_stag_temp_stag"`
- `inputs`: the inputs exactly as given to `solve()`, units included
- `meta`: the metadata given to `solve(meta=...)` or in the config's `[meta]` table, unchanged (present only if given)

## Methods

### `__str__`

A formatted summary of the flow properties:

```python
state = solve(mach=7.0, pres=1000.0, temp=200.0)
print(state)
```

### `__repr__`

A one-line representation for debugging:

```python
repr(solve(mach=6.0, pres_stag=(140, "psi"), temp_stag=420))
# FlowState(mach=6.0, pres=611.4, temp=51.2, re1=1.08e+07)
```

### `to_dict` and `from_dict`

`to_dict()` gives the serializable dictionary (each dimensional value as `[value, "unit"]`) that `write_json` writes; `FlowState.from_dict(data)` rebuilds the state from it, and `read_json` uses it. See [Output Formats](../user-guide/output.md).

## Example

```python
from flow_state import solve

state = solve(mach=7.0, altitude=30_000)

print(f"Mach: {state.mach}")
print(f"Velocity: {state.uvel:.1f} m/s")
print(f"Unit Reynolds: {state.re1:.2e} /m")
print(f"Stagnation temperature: {state.temp_stag:.1f} K")
print(state.provenance["builder"])   # from_mach_altitude_atmosphere
```

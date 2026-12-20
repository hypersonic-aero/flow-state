# Output Formats

`flow_state` can output results to JSON or TOML files for use in other tools or for record-keeping.

## JSON Output

### CLI

Use `--output` to write results to a JSON file:

```bash
flow-state run --mach 6 --pres-stag 140 --pres-stag-unit psi --temp-stag 420 --output results.json
```

### Python

```python
from flow_state import solve
from flow_state.io import write_json

state = solve(mach=6, pres_stag=(140, "psi"), temp_stag=420)
write_json(state, "results.json")
```

### Format

Each value is stored as `[value, "unit"]` for self-documentation:

```json
{
  "gas_model": "air",
  "transport_model": {
    "type": "sutherland",
    "parameters": {
      "mu_ref": 1.716e-5,
      "T_ref": 273.15,
      "S": 110.4
    }
  },
  "pres": [611.362, "Pa"],
  "temp": [51.2195, "K"],
  "dens": [0.0415816, "kg/m^3"],
  "mach": [6.0, "-"],
  "uvel": [860.823, "m/s"],
  "re1": [1.08248e7, "1/m"],
  "pres_stag": [965266.0, "Pa"],
  "temp_stag": [420.0, "K"],
  "provenance": {
    "builder": "from_mach_pres_stag_temp_stag",
    "inputs": {
      "mach": 6.0,
      "pres_stag": [140, "psi"],
      "temp_stag": 420
    },
    "meta": {
      "case": "BAM6QT run 42",
      "date": "2026-12-19"
    }
  }
}
```

(Values shortened; the file has all digits and every field of the state.)

The `provenance` field records how the state was computed: `builder` names the builder `solve()` used, `inputs` the inputs exactly as provided, and `meta` the metadata given to `solve(meta=...)` or in the config's `[meta]` table, unchanged (only if given).

### Reading JSON

Use `read_json()` to reconstruct the complete `FlowState`, including its transport
specification and turbulence scales:

```python
from flow_state.io import read_json

state = read_json("results.json")
```

## TOML Output

```python
from flow_state import solve
from flow_state.io import write_toml

state = solve(mach=6, pres_stag=(140, "psi"), temp_stag=420)
write_toml(state, "results.toml")
```

Fields that are not set (for example `altitude` of a wind-tunnel state) are left out: TOML has no null value.

## Legacy `.dat` Output

`write_flow_conditions_dat(state, path)` (or `flow-state run --dat`) writes the fixed-format `flow_conditions.dat` read by downstream CFD tools: one `label : value [unit]` line per quantity. Its last line names the gas (`gas model, gas : air`), so tools that carry the file's values into HDF5 attributes keep the gas with them.

## Converting to Dict

For custom processing, use `to_dict()`:

```python
state = solve(mach=6, pres_stag=(140, "psi"), temp_stag=420)
data = state.to_dict()

# Access values
pres_value, pres_unit = data["pres"]  # [611.36, "Pa"]
```

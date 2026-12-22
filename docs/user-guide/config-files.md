# Config Files

`flow_state` reads flow conditions from TOML configuration files: useful for documenting setups, sharing conditions and keeping them under version control. `flow-state init` writes a commented template.

## Usage

### CLI

```bash
flow-state init                          # writes flow_config.toml
flow-state run                           # reads flow_config.toml
flow-state run -c myconfig.toml -o results.json
```

With a config file, the gas, atmosphere and reference length are set in the file: `--gas`, `--atm` and `--lref` on the command line are an error, as is `--config` together with flow inputs such as `--mach` (one of them would be ignored). See [CLI](cli.md).

### Python

```python
from flow_state import solve
from flow_state.io import read_config

kwargs = read_config("myconfig.toml")
state = solve(**kwargs)
```

## Validation

The file is checked before anything is computed:

- **Unknown keys fail**, so a typo such as `lrefs` or `pres_stg` is reported instead of ignored. The only table with free keys is [`[meta]`](#meta).
- Wrong types, unknown units, unknown gas or atmosphere names and out-of-range values (negative pressure, temperature below absolute zero, month 13, ...) fail with a message naming the key.
- The flow inputs given must be **exactly one input set** (below). Over-specified inputs (a complete set plus more) and incomplete inputs (no complete set) fail with a message naming the extra or missing keys; see [Solvers](../api/solvers.md#errors).

## Input Sets

Give exactly one of these sets of flow inputs:

| Keys | Use |
|------|-----|
| `pres`, `temp` | state at rest (no velocity) |
| `pres`, `temp`, `mach` | static state and Mach number |
| `pres`, `temp`, `uvel` | static state and velocity |
| `mach`, `pres_stag`, `temp_stag` | wind tunnel: stagnation conditions |
| `altitude`, `mach` | flight: geometric altitude in an atmosphere model |
| `altitude`, `uvel` | flight: geometric altitude and velocity |
| `re1`, `temp`, `mach` | target unit Reynolds number, solves for the pressure |
| `re1`, `pres`, `mach` | target unit Reynolds number, solves for the temperature |
| `re1`, `mach`, `temp_stag` | target unit Reynolds number, solves for the pressure |
| `re1`, `pres_stag`, `temp_stag` | target unit Reynolds number, solves for the Mach number (high-Mach side) |
| `re1`, `mach` | target unit Reynolds number, solves for the geometric altitude (0 to 86 km) |

### Examples

Wind tunnel:

```toml
# mach number [-]
mach = 6.0
# stagnation pressure
pres_stag = [140, "psi"]
# stagnation temperature [K]
temp_stag = 420
```

Flight (US Standard Atmosphere 1976 by default):

```toml
# mach number [-]
mach = 7.0
# geometric altitude above sea level [m]
altitude = 25000
```

Flight with velocity and a CIRA86 atmosphere:

```toml
# geometric altitude above sea level
altitude = [30, "km"]
# flight velocity
uvel = [2000, "m/s"]

[atmosphere]
# model name (ussa76, cira86)
model = "cira86"
# latitude [deg], -80 to 80 (north positive)
latitude = 35
# month of the year, 1 to 12
month = 7
```

## Keys

Dimensional values are a number in SI units or a `[value, "unit"]` pair.

| Key | Type | Description |
|-----|------|-------------|
| `mach` | float > 0 | Mach number |
| `pres` | number or [value, "unit"] | Static pressure (default unit Pa) |
| `temp` | number or [value, "unit"] | Static temperature (default unit K) |
| `uvel` | number or [value, "unit"] | Velocity (default unit m/s) |
| `pres_stag` | number or [value, "unit"] | Stagnation pressure (default unit Pa) |
| `temp_stag` | number or [value, "unit"] | Stagnation temperature (default unit K) |
| `altitude` | number or [value, "unit"] | **Geometric** altitude above sea level (default unit m) |
| `re1` | float > 0 | Unit Reynolds number [1/m] |
| `lref` | number or [value, "unit"] | Reference length for the turbulence scales (default 1 m) |
| `pr` | float > 0 | Prandtl number (default 0.71) |
| `gas` | string | Gas: `"air"` (default), `"nitrogen"` / `"n2"` |
| `notes` | string | Free text stored with the state |
| `atm` | string | Atmosphere model name, `"ussa76"` (default) or `"cira86"`; short form of the `[atmosphere]` table |

### `[atmosphere]`

Use either `atm` or this table, not both.

| Key | Type | Description |
|-----|------|-------------|
| `model` | string | `"ussa76"` (default) or `"cira86"` |
| `latitude` | float | Latitude for CIRA86 [deg], −80 to 80 (default 45) |
| `month` | int | Month for CIRA86, 1 to 12 (default 1) |

TOML puts every key after a table header into that table, so keep the tables at the end of the file.

### `[meta]` {#meta}

An optional table for anything you want to keep with the result: case name, run number, date, source, operator. It takes any keys, nested tables and arrays. `flow_state` never reads it; the table is stored unchanged as `provenance["meta"]` of the flow state and written to the JSON output.

```toml
[meta]
# name of the case
case = "BAM6QT run 42"
# date of the run (a TOML date, no quotes)
date = 2026-12-19
# where the conditions come from
source = "tunnel log"
# nested table
[meta.tunnel]
name = "BAM6QT"
runs = [1, 2, 3]
```

JSON has no date type, so TOML dates and times are stored as ISO 8601 strings: `2026-12-19` becomes `"2026-12-19"`, `1979-05-27T07:32:00-08:00` becomes `"1979-05-27T07:32:00-08:00"`, `07:32:00` becomes `"07:32:00"`.

## Unit Syntax

Use `[value, "unit"]` arrays for non-SI units:

```toml
pres_stag = [140, "psi"]
altitude = [100000, "ft"]
temp = [25, "C"]
uvel = [3500, "kts"]
```

| Quantity | Units |
|----------|-------|
| Pressure | Pa, psi, atm, bar, torr |
| Temperature | K, C, F, R (Rankine) |
| Length, altitude | m, ft, km, mi |
| Velocity | m/s, ft/s, kts (knots), mph, kph (km/h) |

## Downloadable Examples

See [Examples](../examples.md#config-files) for ready-to-use config files (BAM6QT, AEDC T9, HIFiRE-1, STORT), and `flow-state examples` for the examples shipped with the package.

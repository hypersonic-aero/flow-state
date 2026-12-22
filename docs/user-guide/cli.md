# Command Line Interface

`flow_state` includes a CLI, `flow-state`, for calculations without writing Python code.

## Commands

### `flow-state init`

Write a commented template configuration file:

```bash
flow-state init                    # creates flow_config.toml
flow-state init -o myconfig.toml   # custom filename
flow-state init --force            # overwrite existing
```

### `flow-state run`

Compute a flow state from flow inputs given as options, or from a config file, and write it as JSON (`flow_conditions.json` by default).

- **Options:** give one [input set](config-files.md#input-sets) as options, e.g. `--mach` and `--altitude`.
- **Config file:** without flow inputs on the command line, `run` reads the config file given with `--config` / `-c`, or `flow_config.toml` in the current folder.

### `flow-state examples`

List the examples shipped with the package, or copy one into the current folder:

```bash
flow-state examples            # list name and description
flow-state examples bam6qt     # copy flow_config.toml of the BAM6QT example
flow-state run                 # run it
```

### `flow-state recover`

Reconstruct `flow_conditions.json` from root attributes stored in an HDF5
base-flow file:

```bash
flow-state recover base_flow.hdf5
flow-state recover base_flow.hdf5 --output recovered_conditions.json --quiet
```

The command recognizes current attribute names such as `mach`, `re1`,
`temp_inf`, `pres_inf`, `temp_stag`, and `pres_stag`, as well as legacy
short names embedded in descriptive attributes such as `m`, `p_inf`, `t_inf`,
`p0`, and `t0`. It reports an error listing the recognized metadata when the
file does not contain a complete solver input combination. The gas comes from
the stated constants first: \(\gamma = 1.4\) with \(R = R^*/\mathcal{M}_0 =
287.0531\) J/(kg·K) is air, and \(\gamma = 1.4\) with \(R = 296.8\) J/(kg·K) is
nitrogen (to a relative \(10^{-6}\)); any other pair, such as \(R = 287.15\), is a
perfect gas with the file's values, named after the `gas_model` or `gas`
attribute and with that gas's viscosity. Without both constants, the gas comes
from the `gas_model` or `gas` attribute.

## Flow Inputs as Options

```bash
# wind tunnel (stagnation conditions)
flow-state run --mach 6 --pres-stag 140 --pres-stag-unit psi --temp-stag 420

# flight: geometric altitude and Mach number
flow-state run --mach 7 --altitude 25000

# flight: geometric altitude and velocity, CIRA86 atmosphere
flow-state run --altitude 30 --altitude-unit km --uvel 2000 --atm cira86

# target unit Reynolds number: solves for the altitude (0 to 86 km)
flow-state run --mach 5.3 --re1 12.8e6

# nitrogen
flow-state run --mach 10 --pres-stag 1800 --pres-stag-unit psi --temp-stag 1000 --gas n2
```

The inputs must be exactly one input set; over-specified or incomplete inputs fail with a message naming the extra or missing ones:

```text
$ flow-state run --altitude 25000 --mach 6 --uvel 1800
Error computing flow state: over-specified inputs: mach + uvel + altitude
  altitude + mach already set the state; also given: uvel
  altitude + uvel already set the state; also given: mach
```

A value of 0 counts as given (`--altitude 0` is sea level).

## Config File

For reproducible, documented conditions:

```bash
flow-state run --config bam6qt.toml
flow-state run -c myconfig.toml -o results.json
```

See [Config Files](config-files.md) for the TOML format and [Examples](../examples.md#cli) for downloadable configs.

## Conflicting Options

Options that would be ignored are an error instead, naming the options:

| Given | Error |
|-------|-------|
| a unit option without its value, e.g. `--pres-unit psi` without `--pres` | `error: --pres-unit without --pres` |
| `--gas`, `--atm` or `--lref` with a config file (no flow inputs as options) | `error: --gas cannot be combined with the config file flow_config.toml; set them in the file` |
| `--config` together with flow inputs as options | `error: --config cannot be combined with --mach; give the flow inputs in the file or on the command line` |

## Options Reference

| Option | Short | Description |
|--------|-------|-------------|
| `--mach` | `-m` | Mach number |
| `--uvel` | | Velocity (default: m/s) |
| `--uvel-unit` | | Velocity unit: m/s, ft/s, kts, mph, kph |
| `--pres-stag` | | Stagnation pressure (default: Pa) |
| `--pres-stag-unit` | | Pressure unit: Pa, psi, atm, bar, torr |
| `--temp-stag` | | Stagnation temperature [K] |
| `--altitude` | `-a` | Geometric altitude above sea level (default: m) |
| `--altitude-unit` | | Altitude unit: m, ft, km, mi |
| `--pres` | | Static pressure (default: Pa) |
| `--pres-unit` | | Pressure unit: Pa, psi, atm, bar, torr |
| `--temp` | | Static temperature (default: K) |
| `--temp-unit` | | Temperature unit: K, C, F, R |
| `--re1` | | Unit Reynolds number [1/m] |
| `--gas` | | Gas: air, n2 |
| `--atm` | | Atmosphere model: ussa76, cira86 |
| `--lref` | | Reference length [m] |
| `--config` | `-c` | Config file (TOML); default `flow_config.toml` when no flow inputs are given |
| `--output` | `-o` | Output file (JSON); default `flow_conditions.json` |
| `--dat` | | Also write the legacy `flow_conditions.dat` |
| `--quiet` | `-q` | Suppress the summary |

The global options `--version` / `-V` and `--verbose` / `-v` go before the command (`flow-state -v run ...`).

## Output

By default, `run` writes `flow_conditions.json` and prints a summary:

```
FlowState Summary
=================
  pres     = 6.1136e+02 Pa
  temp     = 51.22 K
  ...
```

Use `--output` for another file name, `--quiet` to suppress the summary and `--dat` for the legacy `.dat` file. See [Output Formats](output.md).

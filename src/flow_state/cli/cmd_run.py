"""Compute and write a flow state from CLI or TOML inputs."""

# --------------------------------------------------
# load necessary modules
# --------------------------------------------------
from __future__ import annotations

import logging
from pathlib import Path
from typing import Annotated

import typer

from flow_state.cli.constants import DEFAULT_CONFIG, DEFAULT_OUTPUT
from flow_state.io import read_config, write_flow_conditions_dat, write_json
from flow_state.solvers import solve

# --------------------------------------------------
# set up logger
# --------------------------------------------------
logger = logging.getLogger(__name__)


# --------------------------------------------------
# helper: a command-line value with its unit option
# --------------------------------------------------
def _with_unit(value: float, unit: str | None) -> float | tuple[float, str]:
    """
    A command-line value as solve() takes it.

    Args:
        value: The number given.
        unit: Its unit option, or None for SI units.

    Returns:
        (value, unit) if a unit is given, otherwise the number (SI units).
    """
    if unit:
        given = (value, unit)
    else:
        given = value

    return given


# --------------------------------------------------
# subcommand: run
# --------------------------------------------------
def cmd_run(
    mach: Annotated[float | None, typer.Option("--mach", "-m", help="Mach number")] = None,
    uvel: Annotated[
        float | None,
        typer.Option("--uvel", help="Velocity (default: m/s)"),
    ] = None,
    uvel_unit: Annotated[
        str | None,
        typer.Option("--uvel-unit", help="Velocity unit (m/s, ft/s, kts, mph, kph)"),
    ] = None,
    pres_stag: Annotated[
        float | None,
        typer.Option("--pres-stag", help="Stagnation pressure (default: Pa)"),
    ] = None,
    pres_stag_unit: Annotated[
        str | None,
        typer.Option("--pres-stag-unit", help="Stagnation pressure unit (Pa, psi, atm, bar)"),
    ] = None,
    temp_stag: Annotated[
        float | None,
        typer.Option("--temp-stag", help="Stagnation temperature (K)"),
    ] = None,
    altitude: Annotated[
        float | None,
        typer.Option("--altitude", "-a", help="Geometric altitude (default: m)"),
    ] = None,
    altitude_unit: Annotated[
        str | None,
        typer.Option("--altitude-unit", help="Altitude unit (m, ft, km)"),
    ] = None,
    pres: Annotated[
        float | None,
        typer.Option("--pres", help="Static pressure (default: Pa)"),
    ] = None,
    pres_unit: Annotated[
        str | None,
        typer.Option("--pres-unit", help="Static pressure unit (Pa, psi, atm, bar)"),
    ] = None,
    temp: Annotated[
        float | None,
        typer.Option("--temp", help="Static temperature (default: K)"),
    ] = None,
    temp_unit: Annotated[
        str | None,
        typer.Option("--temp-unit", help="Static temperature unit (K, C, F, R)"),
    ] = None,
    re1: Annotated[
        float | None,
        typer.Option("--re1", help="Unit Reynolds number [1/m]"),
    ] = None,
    gas: Annotated[str | None, typer.Option("--gas", help="Gas type (air, n2)")] = None,
    atm: Annotated[
        str | None,
        typer.Option("--atm", help="Atmosphere model (ussa76, cira86)"),
    ] = None,
    lref: Annotated[
        float | None,
        typer.Option("--lref", help="Reference length (m)"),
    ] = None,
    config: Annotated[
        Path | None,
        typer.Option(
            "--config",
            "-c",
            help="Input config file (TOML); not combined with direct flow inputs. "
            "Defaults to flow_config.toml when no flow inputs are given.",
        ),
    ] = None,
    output: Annotated[
        Path,
        typer.Option(
            "--output",
            "-o",
            help="Output file (JSON). Defaults to flow_conditions.json in the current directory.",
        ),
    ] = Path(DEFAULT_OUTPUT),
    dat: Annotated[
        bool,
        typer.Option("--dat", help="Write legacy .dat file (flow_conditions.dat)."),
    ] = False,
    quiet: Annotated[
        bool,
        typer.Option("--quiet", "-q", help="Suppress summary output."),
    ] = False,
) -> None:
    """Compute a flow state from direct options or a configuration file."""

    # flow inputs given on the command line, by option name (compared with
    # None, so a value of 0, such as --altitude 0, counts as given)
    direct_inputs = {
        "--mach": mach,
        "--uvel": uvel,
        "--pres-stag": pres_stag,
        "--temp-stag": temp_stag,
        "--altitude": altitude,
        "--pres": pres,
        "--temp": temp,
        "--re1": re1,
    }
    given_inputs = []
    for flag, value in direct_inputs.items():
        if value is not None:
            given_inputs.append(flag)
    has_direct_options = len(given_inputs) > 0

    # without flow inputs on the command line, they come from the config file
    if config:
        config_path = config
    else:
        config_path = Path(DEFAULT_CONFIG)

    # check: a unit option needs its value (a unit alone would be ignored)
    unit_options = [
        ("--uvel-unit", uvel_unit, "--uvel", uvel),
        ("--pres-stag-unit", pres_stag_unit, "--pres-stag", pres_stag),
        ("--altitude-unit", altitude_unit, "--altitude", altitude),
        ("--pres-unit", pres_unit, "--pres", pres),
        ("--temp-unit", temp_unit, "--temp", temp),
    ]
    units_without_value = []
    for unit_flag, unit_value, value_flag, value in unit_options:
        if unit_value is not None and value is None:
            units_without_value.append(f"{unit_flag} without {value_flag}")
    if units_without_value:
        typer.echo(f"error: {', '.join(units_without_value)}", err=True)
        raise typer.Exit(1)

    # check: an explicit config file and flow inputs on the command line
    # exclude each other (one of them would be ignored)
    if config is not None and has_direct_options:
        typer.echo(
            f"error: --config cannot be combined with {', '.join(given_inputs)}; "
            "give the flow inputs in the file or on the command line",
            err=True,
        )
        raise typer.Exit(1)

    # check: with a config file, the gas, atmosphere and reference length
    # belong in the file (on the command line they would be ignored)
    if not has_direct_options:
        file_options = {"--gas": gas, "--atm": atm, "--lref": lref}
        conflicting = []
        for flag, value in file_options.items():
            if value is not None:
                conflicting.append(flag)
        if conflicting:
            typer.echo(
                f"error: {', '.join(conflicting)} cannot be combined with the config file "
                f"{config_path}; set them in the file",
                err=True,
            )
            raise typer.Exit(1)

    # build the solver inputs from the direct options given (units as (value, unit) tuples)
    if has_direct_options:
        solve_kwargs: dict[str, object] = {}
        if mach is not None:
            solve_kwargs["mach"] = mach
        if uvel is not None:
            solve_kwargs["uvel"] = _with_unit(uvel, uvel_unit)
        if pres_stag is not None:
            solve_kwargs["pres_stag"] = _with_unit(pres_stag, pres_stag_unit)
        if temp_stag is not None:
            solve_kwargs["temp_stag"] = temp_stag
        if altitude is not None:
            solve_kwargs["altitude"] = _with_unit(altitude, altitude_unit)
        if pres is not None:
            solve_kwargs["pres"] = _with_unit(pres, pres_unit)
        if temp is not None:
            solve_kwargs["temp"] = _with_unit(temp, temp_unit)
        if re1 is not None:
            solve_kwargs["re1"] = re1
        if gas is not None:
            solve_kwargs["gas"] = gas
        if atm is not None:
            solve_kwargs["atm"] = atm
        if lref is not None:
            solve_kwargs["lref"] = lref
    else:
        # read the solver inputs from the config file (default: flow_config.toml)
        # check: the config exists, otherwise point to `flow-state init`
        if not config_path.exists():
            typer.echo(
                f"error: {config_path} not found; give the flow inputs as options "
                "(--mach, ...) or run 'flow-state init' to create a config",
                err=True,
            )
            raise typer.Exit(1)

        # read and parse the config
        try:
            solve_kwargs = read_config(config_path)
        except (OSError, ValueError) as error:
            typer.echo(f"error: {config_path}: {error}", err=True)
            raise typer.Exit(1) from error

    # compute the flow state
    try:
        state = solve(**solve_kwargs)
    except (ValueError, TypeError) as error:
        typer.echo(f"error: could not compute the flow state: {error}", err=True)
        raise typer.Exit(1) from error

    # debug output for devs
    if state.provenance:
        for key, value in state.provenance.items():
            logger.debug("%s: %s", key, value)
    logger.debug("gas_model:       %s", state.gas_model)
    logger.debug("transport_model: %s", state.transport_model)

    # write the flow-state JSON
    write_json(state, output)
    typer.echo(f"Wrote {output}")

    # write the legacy flow_conditions.dat when asked for
    if dat:
        dat_path = Path("flow_conditions.dat")
        write_flow_conditions_dat(state, dat_path)
        typer.echo(f"Wrote {dat_path}")

    # print the summary unless --quiet
    if not quiet:
        typer.echo("")
        typer.echo(str(state))

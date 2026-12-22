# API Reference

Technical reference for the `flow_state` package.

## Package Architecture

See the [Architecture](architecture.md) page for a visual overview of how modules relate.

## Modules

Hand-written reference; the docstrings in the source give the full argument lists.

- [FlowState](core.md): The main dataclass containing flow properties
- [Solvers](solvers.md): The `solve()` function and input combinations
- [Solvers: Custom Atmosphere Models](solvers.md#custom-atmosphere-models): an atmosphere of your own in `solve()`

The gas, transport and atmosphere models are packages of their own, with their own documentation:

- [gas-models](https://hypersonic-aero.github.io/gas-models): gas models (`PerfectGas`, `ParkAir`, `EquilibriumAir`), viscosity laws (Sutherland, Keyes, power law), the gas registry and the gas constants of air
- [atmosphere-models](https://hypersonic-aero.github.io/atmosphere-models): `USSA76`, `CIRA86`, `AtmosphereState`, geometric and geopotential altitude
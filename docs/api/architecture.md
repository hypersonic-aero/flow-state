# Package Architecture

Visual overview of the `flow_state` module structure and data flow. The gas and transport models ([gas-models](https://hypersonic-aero.github.io/gas-models)) and the atmosphere models ([atmosphere-models](https://hypersonic-aero.github.io/atmosphere-models)) are packages of their own and appear as one node each.

## Module Dependency Graph

![flow_state architecture](../assets/architecture.svg)

[Download architecture (SVG)](../assets/architecture.svg){ .md-button download="flow_state_architecture.svg" }
[View in browser](../assets/architecture.svg){ .md-button target="_blank" }

??? info "Regenerate"

    ```bash
    pydeps src/flow_state --noshow --max-bacon=4 --cluster --only flow_state gas_models atmosphere_models -o docs/assets/architecture.svg
    ```

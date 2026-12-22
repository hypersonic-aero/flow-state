"""
I/O utilities for flow_state.

Modules:
    read_config    - read TOML config file
    flow_config    - validation of the config (pydantic)
    write_data     - write JSON/TOML output
    read_data      - read JSON output back into a FlowState
    print_summary  - human-readable terminal output
    legacy_dat     - legacy flow_conditions.dat format
    hdf5           - read HDF5 root attributes (for recover)
    examples       - bundled example cases
"""

# --------------------------------------------------
# load necessary modules
# --------------------------------------------------
from flow_state.io.hdf5 import read_hdf5_attrs
from flow_state.io.legacy_dat import write_flow_conditions_dat
from flow_state.io.print_summary import summary
from flow_state.io.read_config import read_config
from flow_state.io.read_data import read_json
from flow_state.io.write_data import write_json, write_toml

# --------------------------------------------------
# public api
# --------------------------------------------------
__all__ = [
    "read_config",
    "read_hdf5_attrs",
    "read_json",
    "write_json",
    "write_toml",
    "write_flow_conditions_dat",
    "summary",
]

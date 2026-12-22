"""Compressible flow state utilities."""

# --------------------------------------------------
# load necessary modules
# --------------------------------------------------
from importlib.metadata import PackageNotFoundError, version

from flow_state import io
from flow_state.core import FlowState
from flow_state.isentropic import stag_to_stat, stat_to_stag
from flow_state.solvers import (
    from_mach_altitude_atmosphere,
    from_mach_pres_stag_temp_stag,
    from_mach_pres_temp,
    from_mach_re1_atmosphere,
    from_pres_temp,
    from_re1_mach_temp_stag,
    from_re1_pres_mach,
    from_re1_pres_stag_temp_stag,
    from_re1_temp_mach,
    from_uvel_altitude_atmosphere,
    from_uvel_pres_temp,
    solve,
)

# --------------------------------------------------
# load version
# --------------------------------------------------
# read installed package metadata when available
try:
    __version__ = version("flowstate")
except PackageNotFoundError:
    # default for source-tree execution where package metadata is absent
    __version__ = "0+unknown"

# --------------------------------------------------
# public api
# --------------------------------------------------
__all__ = [
    "__version__",
    # namespaces
    "io",
    # core
    "FlowState",
    "solve",
    # builders (for advanced usage), one per valid input set of solve()
    "from_pres_temp",
    "from_mach_pres_temp",
    "from_uvel_pres_temp",
    "from_mach_pres_stag_temp_stag",
    "from_mach_altitude_atmosphere",
    "from_uvel_altitude_atmosphere",
    "from_re1_temp_mach",
    "from_re1_pres_mach",
    "from_re1_pres_stag_temp_stag",
    "from_re1_mach_temp_stag",
    "from_mach_re1_atmosphere",
    # isentropic relations
    "stag_to_stat",
    "stat_to_stag",
]

"""Read metadata from HDF5 flow files."""

# --------------------------------------------------
# load necessary modules
# --------------------------------------------------
from __future__ import annotations

from pathlib import Path
from typing import Any

import h5py


# --------------------------------------------------
# helper: HDF5 values as Python values
# --------------------------------------------------
def _to_python(value: Any) -> object:
    """
    Convert HDF5 scalar values to ordinary Python values.

    Args:
        value: An attribute value as h5py returns it.

    Returns:
        Bytes as text; numpy scalars and one-element arrays as their Python
        value (converted again); other arrays as nested lists; anything else
        unchanged.
    """

    # bytes: decoded text
    if isinstance(value, bytes):
        converted = value.decode("utf-8")
    else:
        # numpy scalars and one-element arrays: their Python value, converted again
        # (item() raises ValueError for larger arrays)
        found = False
        converted = value
        if hasattr(value, "item"):
            try:
                converted = _to_python(value.item())
                found = True
            except ValueError:
                found = False

        # other arrays: nested lists; anything else as it is
        if not found:
            if hasattr(value, "tolist"):
                converted = value.tolist()
            else:
                converted = value

    return converted


# --------------------------------------------------
# public API: read the root attributes
# --------------------------------------------------
def read_hdf5_attrs(path: str | Path) -> dict[str, object]:
    """
    Read root attributes from an HDF5 file without loading its datasets.

    Args:
        path: HDF5 file.

    Returns:
        Attribute name -> value, as ordinary Python values.

    Raises:
        FileNotFoundError: If the file does not exist.
        ValueError: If the file cannot be read as HDF5.
    """

    # check: the file exists
    input_path = Path(path)
    if not input_path.is_file():
        raise FileNotFoundError(f"HDF5 file not found: {input_path}")

    # read the root attributes only
    try:
        with h5py.File(input_path, "r") as hdf5_file:
            attributes = {key: _to_python(value) for key, value in hdf5_file.attrs.items()}
    except OSError as error:
        raise ValueError(f"Could not read HDF5 file {input_path}: {error}") from error

    return attributes

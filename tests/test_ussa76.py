"""
tests for the US Standard Atmosphere 1976 model against the report

Reference values are read off U.S. Standard Atmosphere, 1976 (NOAA-S/T 76-1562);
page numbers are the report's printed page numbers.
"""

# --------------------------------------------------
# load necessary modules
# --------------------------------------------------
import csv
import math
from importlib import resources

import numpy as np
import pytest

from flow_state.atmosphere import (
    USSA76,
    geometric_to_geopotential,
    geopotential_to_geometric,
    gravity,
)
from flow_state.atmosphere import ussa76 as ussa76_module
from flow_state.constants import G0, R0_EARTH

# --------------------------------------------------
# Table I rows below 86 km
# (page, argument, altitude, T as printed [K], P [mb], rho [kg/m^3], M/M0)
# argument "z": geometric pages, first column Z [m]
# argument "h": geopotential pages, first column H [m']
# below 86 km the table's T column is the molecular-scale temperature T_M
# (p. 9); the model returns the kinetic T = T_M * M/M0, with M/M0 from table 8
# (p. 9) between 80 and 86 km (None: no table 8 value at this altitude)
# --------------------------------------------------
TABLE_I_LOWER = [
    # sea level and 1 km
    (53, "z", 0.0, 288.150, 1.01325e3, 1.2250, 1.0),
    (53, "z", 1000.0, 281.651, 8.9876e2, 1.1117, 1.0),
    # both sides of H = 11 km'
    (56, "h", 10950.0, 216.975, 2.2811e2, 3.6625e-1, 1.0),
    (58, "h", 11100.0, 216.650, 2.2277e2, 3.5822e-1, 1.0),
    (59, "z", 11000.0, 216.774, 2.2699e2, 3.6480e-1, 1.0),
    (59, "z", 11100.0, 216.650, 2.2346e2, 3.5932e-1, 1.0),
    # both sides of H = 20 km'
    (60, "h", 19900.0, 216.650, 5.5619e1, 8.9434e-2, 1.0),
    (60, "h", 20100.0, 216.750, 5.3892e1, 8.6618e-2, 1.0),
    (61, "z", 20000.0, 216.650, 5.5293e1, 8.8910e-2, 1.0),
    (61, "z", 20100.0, 216.687, 5.4433e1, 8.7513e-2, 1.0),
    # both sides of H = 32 km'
    (62, "h", 31800.0, 228.450, 8.9435, 1.3638e-2, 1.0),
    (62, "h", 32200.0, 229.210, 8.4249, 1.2805e-2, 1.0),
    (63, "z", 32000.0, 228.490, 8.8906, 1.3555e-2, 1.0),
    (63, "z", 32200.0, 228.756, 8.6314, 1.3145e-2, 1.0),
    # both sides of H = 47 km'
    (64, "h", 46800.0, 270.090, 1.1374, 1.4671e-3, 1.0),
    (64, "h", 47200.0, 270.650, 1.0814, 1.3919e-3, 1.0),
    (65, "z", 47200.0, 270.236, 1.1299, 1.4567e-3, 1.0),
    (65, "z", 47400.0, 270.650, 1.1022, 1.4187e-3, 1.0),
    # both sides of H = 51 km'
    (64, "h", 50500.0, 270.650, 7.1299e-1, 9.1774e-4, 1.0),
    (64, "h", 51500.0, 269.250, 6.2834e-1, 8.1298e-4, 1.0),
    (65, "z", 51000.0, 270.650, 7.0458e-1, 9.0690e-4, 1.0),
    (65, "z", 51500.0, 270.409, 6.6214e-1, 8.5305e-4, 1.0),
    # both sides of H = 71 km'
    (66, "h", 70500.0, 216.050, 4.2830e-2, 6.9061e-5, 1.0),
    (66, "h", 71500.0, 213.650, 3.6530e-2, 5.9566e-5, 1.0),
    (67, "z", 71000.0, 216.846, 4.4795e-2, 7.1966e-5, 1.0),
    (67, "z", 71500.0, 215.477, 4.1464e-2, 6.7037e-5, 1.0),
    (67, "z", 72000.0, 214.263, 3.8362e-2, 6.2374e-5, 1.0),
    # 80 to 86 km: kinetic temperature with table 8
    (67, "z", 82000.0, 194.739, 7.5009e-3, 1.3418e-5, 0.999941),
    (67, "z", 84000.0, 190.841, 5.3105e-3, 9.6940e-6, 0.999786),
    (67, "z", 85500.0, 187.920, 4.0802e-3, 7.5641e-6, 0.999641),
    (66, "h", 84500.0, 187.650, 3.9814e-3, 7.3914e-6, None),
]

# --------------------------------------------------
# Table I rows above 86 km (geometric pages), copied from the report
# (page, z [m], T [K], P [Pa], rho [kg/m^3])
# --------------------------------------------------
TABLE_I_UPPER = [
    (68, 86000.0, 186.87, 3.7338e-1, 6.958e-6),
    (68, 86500.0, 186.87, 3.4163e-1, 6.366e-6),
    (68, 100000.0, 195.08, 3.2011e-2, 5.604e-7),
    (69, 150000.0, 634.39, 4.5422e-4, 2.076e-9),
    (70, 300000.0, 976.01, 8.7704e-6, 1.916e-11),
    (72, 500000.0, 999.24, 3.0236e-7, 5.215e-13),
    (73, 1000000.0, 1000.00, 7.5138e-9, 3.561e-15),
]


# --------------------------------------------------
# helper: the packaged Table I data (86-1000 km)
# --------------------------------------------------
def read_upper_table() -> dict[str, np.ndarray]:
    """Columns of the packaged CSV as arrays."""

    table_file = resources.files("flow_state.atmosphere").joinpath("data/ussa76_86_1000km.csv")
    with table_file.open("r", encoding="utf-8") as handle:
        lines = [line for line in handle if not line.startswith("#")]
    rows = list(csv.DictReader(lines))
    columns = {name: np.array([float(row[name]) for row in rows]) for name in rows[0]}

    return columns


# --------------------------------------------------
# tests: values against the report's tables
# --------------------------------------------------
@pytest.mark.parametrize(
    ("page", "argument", "altitude", "temp", "pres_mb", "dens", "m_ratio"), TABLE_I_LOWER
)
def test_table_i_below_86km(page, argument, altitude, temp, pres_mb, dens, m_ratio) -> None:
    """T, P and rho below 86 km match Table I to its printed digits"""

    # geopotential rows go through the conversion, eq (19)
    if argument == "h":
        z = geopotential_to_geometric(altitude)
    else:
        z = altitude
    state = USSA76()(z)

    # P and rho are printed with 5 digits, T with 3 decimals
    assert state.pres == pytest.approx(pres_mb * 100.0, rel=1e-4), f"p. {page}"
    assert state.dens == pytest.approx(dens, rel=1e-4), f"p. {page}"
    if m_ratio is not None:
        assert state.temp == pytest.approx(temp * m_ratio, abs=6e-4), f"p. {page}"


@pytest.mark.parametrize(("page", "z", "temp", "pres", "dens"), TABLE_I_UPPER)
def test_table_i_above_86km(page, z, temp, pres, dens) -> None:
    """T, P and rho at Table I rows from 86 to 1000 km"""

    state = USSA76()(z)

    # rows are interpolation nodes: P and rho reproduce the table (the 86 km
    # node holds the lower model's value, equal within the table's rounding);
    # T from eqs (24)-(32) matches the 2 printed decimals
    assert state.pres == pytest.approx(pres, rel=2e-5), f"p. {page}"
    assert state.dens == pytest.approx(dens, rel=1e-4), f"p. {page}"
    assert state.temp == pytest.approx(temp, abs=5.1e-3), f"p. {page}"


def test_upper_temperature_closed_form_matches_every_row() -> None:
    """eqs (24)-(32) reproduce the printed T of every Table I row above 86 km"""

    table = read_upper_table()
    state = USSA76()(table["z_m"])

    # printed with 2 decimals
    assert np.max(np.abs(state.temp - table["temp_k"])) <= 5.1e-3


def test_upper_interpolation_error_bound() -> None:
    """log-linear interpolation error, measured by leaving each row out"""

    table = read_upper_table()
    z = table["z_m"]

    # interpolate every interior row from its two neighbours (twice the table
    # spacing): largest error 0.33 % (P) and 0.45 % (rho), near 110 km where T
    # rises fastest; at the table's own spacing the error is about a quarter
    for name in ("pres_pa", "dens_kg_m3"):
        log_values = np.log(table[name])
        weight = (z[1:-1] - z[:-2]) / (z[2:] - z[:-2])
        predicted = np.exp(log_values[:-2] + weight * (log_values[2:] - log_values[:-2]))
        error = np.max(np.abs(predicted / table[name][1:-1] - 1.0))
        assert error < 5e-3, name


# --------------------------------------------------
# tests: continuity at the switch altitudes
# --------------------------------------------------
@pytest.mark.parametrize("h_base", [11000.0, 20000.0, 32000.0, 47000.0, 51000.0, 71000.0])
def test_continuous_at_layer_bases(h_base: float) -> None:
    """T and P are continuous where the layers meet (table 4, p. 3)"""

    model = USSA76()
    z_base = geopotential_to_geometric(h_base)
    below = model(np.nextafter(z_base, -math.inf))
    above = model(np.nextafter(z_base, math.inf))

    assert above.temp == pytest.approx(below.temp, abs=1e-9)
    assert above.pres == pytest.approx(below.pres, rel=1e-12)


def test_join_at_86km() -> None:
    """lower and upper model meet at 86 km without a step"""

    model = USSA76()
    at_86 = model(86000.0)
    above = model(np.nextafter(86000.0, math.inf))

    # kinetic temperature T_7 = 186.8673 K, eq (25), p. 10, from both sides
    assert at_86.temp == pytest.approx(186.8673, abs=1e-9)
    assert above.temp == pytest.approx(186.8673, abs=1e-9)

    # pressure and density continuous
    assert above.pres == pytest.approx(at_86.pres, rel=1e-12)
    assert above.dens == pytest.approx(at_86.dens, rel=1e-12)


def test_m_ratio_at_86km_matches_report() -> None:
    """the 86 km M/M0 node (set by continuity) agrees with the printed values"""

    m_ratio = ussa76_module._M_RATIO_AT_NODES[-1]

    # table 8, p. 9: 0.999579; text p. 10: 0.9995788
    assert m_ratio == pytest.approx(0.999579, abs=1e-6)
    assert m_ratio == pytest.approx(0.9995788, abs=1e-6)


# --------------------------------------------------
# tests: geometric and geopotential altitude
# --------------------------------------------------
@pytest.mark.parametrize(
    ("page", "z", "h"),
    [
        (59, 11000.0, 10981.0),
        (65, 51500.0, 51086.0),
        (67, 71000.0, 70216.0),
        (68, 86000.0, 84852.0),
        (73, 1000000.0, 864071.0),
    ],
)
def test_geopotential_matches_table_i(page, z, h) -> None:
    """eq (18) gives the H column of Table I (printed rounded to 1 m)"""

    assert geometric_to_geopotential(z) == pytest.approx(h, abs=0.5), f"p. {page}"


@pytest.mark.parametrize(("page", "h", "z"), [(56, 10950.0, 10969.0), (66, 84500.0, 85638.0)])
def test_geometric_matches_table_i(page, h, z) -> None:
    """eq (19) gives the Z column of the geopotential pages (rounded to 1 m)"""

    assert geopotential_to_geometric(h) == pytest.approx(z, abs=0.5), f"p. {page}"


def test_conversion_round_trip() -> None:
    """eq (19) inverts eq (18), for arrays too"""

    z = np.linspace(-5000.0, 1000000.0, 101)
    z_back = geopotential_to_geometric(geometric_to_geopotential(z))

    assert np.max(np.abs(z_back - z)) < 1e-6


def test_gravity_inverse_square() -> None:
    """eq (17): g0 at sea level, g0 / 4 at z = r0"""

    assert gravity(0.0) == G0
    assert gravity(R0_EARTH) == pytest.approx(G0 / 4.0, rel=1e-15)


# --------------------------------------------------
# tests: range and input types
# --------------------------------------------------
def test_range_ends_accepted() -> None:
    """-5 km and 1000 km (Table I ends, pp. 51 and 73) are valid"""

    model = USSA76()
    assert USSA76.altitude_range == (-5000.0, 1000000.0)
    assert model(-5000.0).temp > model(0.0).temp
    assert model(1000000.0).temp == pytest.approx(1000.0, abs=1e-3)


@pytest.mark.parametrize("altitude", [-5000.1, 1000000.1, math.nan, math.inf])
def test_out_of_range_raises(altitude: float) -> None:
    """altitudes outside -5 to 1000 km (or not finite) are rejected"""

    with pytest.raises(ValueError, match="USSA76"):
        USSA76()(altitude)


def test_array_with_one_bad_altitude_raises() -> None:
    """one altitude out of range rejects the whole array, naming the range"""

    with pytest.raises(ValueError, match="-5000 to 1e\\+06 m"):
        USSA76()(np.array([0.0, 50000.0, 1200000.0]))


def test_array_input_matches_scalar_calls() -> None:
    """arrays (any shape) give the same values as scalar calls"""

    model = USSA76()
    z = np.array(
        [[-5000.0, 0.0, 11000.0], [85999.0, 86000.0, 86000.5], [120000.0, 500000.0, 1000000.0]]
    )
    state = model(z)

    # shape kept, values equal element by element
    assert state.temp.shape == z.shape
    for index in np.ndindex(z.shape):
        single = model(float(z[index]))
        assert state.temp[index] == single.temp
        assert state.pres[index] == single.pres
        assert state.dens[index] == single.dens


def test_scalar_input_gives_floats() -> None:
    """a single altitude gives plain floats"""

    state = USSA76()(30000)

    assert isinstance(state.temp, float)
    assert isinstance(state.pres, float)
    assert isinstance(state.dens, float)
    assert isinstance(state.altitude, float)

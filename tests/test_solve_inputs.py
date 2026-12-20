"""
tests for the input sets of solve(): dispatch, error messages, altitude + uvel,
the re1 + mach altitude search and metadata
"""

# --------------------------------------------------
# load necessary modules
# --------------------------------------------------

import dataclasses
import itertools

import pytest

from flow_state import solvers
from flow_state.atmosphere import USSA76
from flow_state.gas import PerfectGas
from flow_state.solvers import solve
from flow_state.units import convert_velocity

# --------------------------------------------------
# the input sets, written out independently of the registry in flow_state.solvers
# --------------------------------------------------

# the flow inputs of solve()
INPUTS = ("pres", "temp", "mach", "uvel", "pres_stag", "temp_stag", "altitude", "re1")

# each valid input set and the builder it must reach
EXPECTED_BUILDERS = {
    frozenset({"pres", "temp"}): "from_pres_temp",
    frozenset({"pres", "temp", "mach"}): "from_mach_pres_temp",
    frozenset({"pres", "temp", "uvel"}): "from_uvel_pres_temp",
    frozenset({"mach", "pres_stag", "temp_stag"}): "from_mach_pres_stag_temp_stag",
    frozenset({"altitude", "mach"}): "from_mach_altitude_atmosphere",
    frozenset({"altitude", "uvel"}): "from_uvel_altitude_atmosphere",
    frozenset({"re1", "temp", "mach"}): "from_re1_temp_mach",
    frozenset({"re1", "pres", "mach"}): "from_re1_pres_mach",
    frozenset({"re1", "pres_stag", "temp_stag"}): "from_re1_pres_stag_temp_stag",
    frozenset({"re1", "mach", "temp_stag"}): "from_re1_mach_temp_stag",
    frozenset({"re1", "mach"}): "from_mach_re1_atmosphere",
}

# the builders that take the atmosphere model
ATMOSPHERE_BUILDERS = {
    "from_mach_altitude_atmosphere",
    "from_uvel_altitude_atmosphere",
    "from_mach_re1_atmosphere",
}

# one value per input, in SI units (the dispatch test does not solve with them)
VALUES = {
    "pres": 2000.0,
    "temp": 220.0,
    "mach": 6.0,
    "uvel": 1800.0,
    "pres_stag": 1.0e6,
    "temp_stag": 450.0,
    "altitude": 25000.0,
    "re1": 5.0e6,
}


def _all_combinations() -> list[frozenset[str]]:
    """Every present/absent combination of the eight inputs (2^8 = 256)."""

    # all subsets, from the empty one to all eight inputs
    combinations = []
    for size in range(len(INPUTS) + 1):
        for names in itertools.combinations(INPUTS, size):
            combinations.append(frozenset(names))

    return combinations


def _combination_id(names: frozenset[str]) -> str:
    """Test id: the inputs joined with '+', in the order of INPUTS."""

    # name the inputs in a fixed order
    ordered = []
    for name in INPUTS:
        if name in names:
            ordered.append(name)
    combination_id = "+".join(ordered) or "none"

    return combination_id


ALL_COMBINATIONS = _all_combinations()


# --------------------------------------------------
# recorder that stands in for the builders
# --------------------------------------------------
class _Recorder:
    """Stands in for a builder: records its name and the keyword arguments it got."""

    def __init__(self, name: str, calls: list) -> None:
        self.name = name
        self.calls = calls

    def __call__(self, **kwargs):
        self.calls.append((self.name, kwargs))
        return None


@pytest.fixture
def recorded_calls(monkeypatch) -> list:
    """Replace every builder in the registry by a recorder; return the calls."""

    # one recorder per registry entry, named after the builder it replaces
    calls = []
    for names, input_set in list(solvers.INPUT_SETS.items()):
        recorder = _Recorder(input_set.builder.__name__, calls)
        replaced = dataclasses.replace(input_set, builder=recorder)
        monkeypatch.setitem(solvers.INPUT_SETS, names, replaced)

    return calls


# --------------------------------------------------
# dispatch: all 256 combinations
# --------------------------------------------------


class TestDispatch:
    """every combination of inputs reaches its builder or raises"""

    def test_combination_count(self) -> None:
        """256 combinations: 11 valid sets, the registry holds exactly these"""
        assert len(ALL_COMBINATIONS) == 256
        assert len(EXPECTED_BUILDERS) == 11
        assert set(solvers.INPUT_SETS) == set(EXPECTED_BUILDERS)

    @pytest.mark.parametrize("given", ALL_COMBINATIONS, ids=_combination_id)
    def test_every_combination(self, given: frozenset[str], recorded_calls: list) -> None:
        """valid sets reach their builder with every input; all others raise"""
        kwargs = {}
        for name in given:
            kwargs[name] = VALUES[name]
        expected_builder = EXPECTED_BUILDERS.get(given)

        # valid set: one call, to the expected builder, with all inputs given
        if expected_builder is not None:
            solve(**kwargs)

            assert len(recorded_calls) == 1
            builder_name, builder_kwargs = recorded_calls[0]
            assert builder_name == expected_builder
            passed_inputs = set(builder_kwargs) & set(INPUTS)
            assert passed_inputs == set(given)
            for name in given:
                assert builder_kwargs[name] == VALUES[name]
            assert ("atm" in builder_kwargs) == (expected_builder in ATMOSPHERE_BUILDERS)

        # any other combination: over-specified if it holds a valid set,
        # incomplete otherwise; no builder is called
        else:
            holds_valid_set = False
            for valid_set in EXPECTED_BUILDERS:
                if valid_set <= given:
                    holds_valid_set = True
            if holds_valid_set:
                expected_message = "over-specified inputs"
            elif given:
                expected_message = "incomplete inputs"
            else:
                expected_message = "no flow inputs given"

            with pytest.raises(ValueError, match=expected_message):
                solve(**kwargs)
            assert recorded_calls == []


# --------------------------------------------------
# error messages
# --------------------------------------------------


class TestErrorMessages:
    """the two messages say what to change"""

    def test_over_specified_names_the_sets_and_the_extra_inputs(self) -> None:
        """each complete set found is named with the inputs given beyond it"""
        with pytest.raises(ValueError) as error:
            solve(altitude=25000.0, mach=6.0, pres=2000.0, temp=220.0)

        message = str(error.value)
        assert message.startswith("over-specified inputs: pres + temp + mach + altitude")
        assert "altitude + mach already set the state; also given: pres, temp" in message
        assert "pres + temp + mach already set the state; also given: altitude" in message
        # pres + temp lies inside pres + temp + mach: not named separately
        assert "  pres + temp already" not in message

    def test_over_specified_mach_and_velocity(self) -> None:
        """Mach number and velocity together over-specify the static state"""
        with pytest.raises(ValueError) as error:
            solve(pres=2000.0, temp=220.0, mach=6.0, uvel=1800.0)

        message = str(error.value)
        assert "pres + temp + mach already set the state; also given: uvel" in message
        assert "pres + temp + uvel already set the state; also given: mach" in message

    def test_incomplete_names_what_is_missing(self) -> None:
        """altitude alone: the closest sets and what they miss, then all sets"""
        with pytest.raises(ValueError) as error:
            solve(altitude=25000.0)

        lines = str(error.value).splitlines()
        assert lines[0] == "incomplete inputs: altitude"
        assert lines[1] == "closest valid sets:"
        assert lines[2] == "  altitude + mach: missing mach"
        assert lines[3] == "  altitude + uvel: missing uvel"
        assert lines[4] == "valid input sets:"
        assert len(lines) == 5 + 11
        assert "  re1 + mach + temp_stag" in lines

    def test_incomplete_names_what_to_remove(self) -> None:
        """inputs that fit no set together: what to add and what to remove"""
        with pytest.raises(ValueError) as error:
            solve(altitude=25000.0, pres=2000.0)

        message = str(error.value)
        assert "  pres + temp: missing temp; remove altitude" in message
        assert "  altitude + mach: missing mach; remove pres" in message
        assert "  altitude + uvel: missing uvel; remove pres" in message

    def test_no_inputs(self) -> None:
        """no flow inputs at all: the list of valid sets"""
        with pytest.raises(ValueError, match="no flow inputs given"):
            solve()


# --------------------------------------------------
# end to end: every valid set describing one flow gives that flow
# --------------------------------------------------


@pytest.fixture(scope="module")
def flight_state():
    """Reference flow: Mach 6 at 25 km in the US Standard Atmosphere 1976."""
    return solve(altitude=25000.0, mach=6.0)


@pytest.mark.parametrize("names", EXPECTED_BUILDERS, ids=_combination_id)
def test_every_valid_set_gives_the_same_flow(names: frozenset[str], flight_state) -> None:
    """each valid set, filled from one flow state, reproduces that state"""

    # inputs taken from the reference state
    reference_values = {
        "pres": flight_state.pres,
        "temp": flight_state.temp,
        "mach": flight_state.mach,
        "uvel": flight_state.uvel,
        "pres_stag": flight_state.pres_stag,
        "temp_stag": flight_state.temp_stag,
        "altitude": flight_state.altitude,
        "re1": flight_state.re1,
    }
    kwargs = {}
    for name in names:
        kwargs[name] = reference_values[name]

    state = solve(**kwargs)

    # the static state always; the flow quantities when there is a velocity
    assert state.provenance["builder"] == EXPECTED_BUILDERS[names]
    assert state.pres == pytest.approx(flight_state.pres, rel=1e-9)
    assert state.temp == pytest.approx(flight_state.temp, rel=1e-9)
    assert state.dens == pytest.approx(flight_state.dens, rel=1e-9)
    if names != frozenset({"pres", "temp"}):
        assert state.mach == pytest.approx(flight_state.mach, rel=1e-9)
        assert state.re1 == pytest.approx(flight_state.re1, rel=1e-9)


# --------------------------------------------------
# altitude + uvel
# --------------------------------------------------


class TestAltitudeVelocity:
    """altitude + uvel: Mach number from the speed of sound at T(z)"""

    def test_equals_altitude_mach(self) -> None:
        """altitude + uvel gives the state of altitude + mach with mach = uvel / a"""
        altitude = 25000.0
        uvel = 1800.0

        # speed of sound of air at the atmosphere's temperature
        temp = USSA76()(altitude).temp
        sound_speed = PerfectGas.air().sound_speed(temp)

        by_uvel = solve(altitude=altitude, uvel=uvel)
        by_mach = solve(altitude=altitude, mach=uvel / sound_speed)

        assert by_uvel.provenance["builder"] == "from_uvel_altitude_atmosphere"
        assert by_uvel.uvel == uvel
        assert by_uvel.atmosphere_model == "ussa76"
        for field in ("pres", "temp", "dens", "mach", "uvel", "re1", "pres_stag", "temp_stag"):
            assert getattr(by_uvel, field) == pytest.approx(getattr(by_mach, field), rel=1e-14)

    def test_units_and_atmosphere(self) -> None:
        """the velocity takes units; the atmosphere model is passed on"""
        state_kts = solve(altitude=(25, "km"), uvel=(3500, "kts"), atm="cira86")
        state_si = solve(altitude=25000.0, uvel=convert_velocity(3500, "kts"), atm="cira86")

        assert state_kts.atmosphere_model == "cira86"
        assert state_kts.mach == pytest.approx(state_si.mach, rel=1e-12)


# --------------------------------------------------
# re1 + mach: altitude search from 0 to 86 km
# --------------------------------------------------


class TestAltitudeSearch:
    """re1 + mach finds the altitude between 0 and 86 km"""

    @pytest.mark.parametrize("altitude", [500.0, 60000.0, 85000.0])
    def test_finds_altitude(self, altitude: float) -> None:
        """the altitude of a known re1 is found, also above 47 km"""
        target = solve(altitude=altitude, mach=8.0)

        state = solve(re1=target.re1, mach=8.0)

        assert state.altitude == pytest.approx(altitude, rel=1e-6)
        assert state.re1 == pytest.approx(target.re1, rel=1e-9)

    @pytest.mark.parametrize("factor", [0.5, 2.0])
    def test_out_of_range_names_the_range(self, factor: float) -> None:
        """re1 below the value at 86 km or above sea level: error naming the range"""
        if factor < 1.0:
            re1_end = solve(altitude=86000.0, mach=8.0).re1
        else:
            re1_end = solve(altitude=0.0, mach=8.0).re1

        with pytest.raises(ValueError) as error:
            solve(re1=factor * re1_end, mach=8.0)

        message = str(error.value)
        assert "is not reached between 0 and 86 km (geometric)" in message
        assert "ussa76" in message


# --------------------------------------------------
# provenance
# --------------------------------------------------


class TestProvenance:
    """provenance names the builder used and carries the metadata"""

    def test_re1_mach_temp_stag_names_its_builder(self) -> None:
        """the builder that delegates to from_re1_temp_mach keeps its own name"""
        state = solve(re1=5.0e6, mach=6.0, temp_stag=450.0)

        assert state.provenance["builder"] == "from_re1_mach_temp_stag"

    def test_meta_stored_unchanged(self) -> None:
        """meta is stored as provenance["meta"], unchanged"""
        meta = {"case": "run 42", "date": "2026-12-19", "tunnel": {"runs": [1, 2, 3]}}

        state = solve(pres=2000.0, temp=220.0, mach=6.0, meta=meta)

        assert state.provenance["meta"] == meta
        assert state.provenance["inputs"] == {"pres": 2000.0, "temp": 220.0, "mach": 6.0}

    def test_meta_is_a_copy(self) -> None:
        """changing the caller's dict afterwards does not change the state"""
        meta = {"tunnel": {"runs": [1, 2, 3]}}

        state = solve(pres=2000.0, temp=220.0, mach=6.0, meta=meta)
        meta["tunnel"]["runs"].append(4)

        assert state.provenance["meta"] == {"tunnel": {"runs": [1, 2, 3]}}

    def test_no_meta_no_key(self) -> None:
        """without meta there is no meta key"""
        state = solve(pres=2000.0, temp=220.0, mach=6.0)

        assert "meta" not in state.provenance

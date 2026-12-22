"""
tests for re1-based solvers (bisection search for flow conditions)
"""

# --------------------------------------------------
# load necessary modules
# --------------------------------------------------

import pytest
from atmosphere_models import get_atmosphere_model
from gas_models.thermo import PerfectGas
from gas_models.transport import Sutherland

from flow_state.isentropic import stag_to_stat
from flow_state.solvers import (
    MACH_SEARCH_RANGE,
    _compute_re1,
    _find_re1_peak,
    from_mach_re1_atmosphere,
    from_re1_pres_mach,
    from_re1_pres_stag_temp_stag,
    from_re1_temp_mach,
)

# --------------------------------------------------
# fixtures for gas and transport models
# --------------------------------------------------


@pytest.fixture
def air():
    return PerfectGas.air()


@pytest.fixture
def sutherland():
    return Sutherland.air()


# --------------------------------------------------
# tests for from_re1_temp_mach (solves for pressure)
# --------------------------------------------------


class TestFromRe1TempMach:
    """tests for from_re1_temp_mach - solves for pressure given re1, temp, mach"""

    def test_roundtrip(self, air, sutherland):
        """solve for pressure, verify re1 matches original"""
        temp = 300.0
        mach = 2.0
        pres_original = 50000.0

        re1 = _compute_re1(pres_original, temp, mach, air, sutherland)

        state = from_re1_temp_mach(re1, temp, mach, air, sutherland)

        assert state.pres == pytest.approx(pres_original, rel=1e-6)
        assert state.re1 == pytest.approx(re1, rel=1e-6)

    def test_high_re1(self, air, sutherland):
        """high unit reynolds number case"""
        re1_target = 1e8
        temp = 200.0
        mach = 3.0

        state = from_re1_temp_mach(re1_target, temp, mach, air, sutherland)

        assert state.re1 == pytest.approx(re1_target, rel=1e-6)

    def test_low_re1(self, air, sutherland):
        """low unit reynolds number (high altitude conditions)"""
        re1_target = 1e5
        temp = 220.0
        mach = 2.0

        state = from_re1_temp_mach(re1_target, temp, mach, air, sutherland)

        assert state.re1 == pytest.approx(re1_target, rel=1e-6)

    def test_subsonic(self, air, sutherland):
        """subsonic mach number case"""
        re1_target = 5e6
        temp = 288.0
        mach = 0.8

        state = from_re1_temp_mach(re1_target, temp, mach, air, sutherland)

        assert state.re1 == pytest.approx(re1_target, rel=1e-6)

    def test_provenance(self, air, sutherland):
        """verify provenance records correct builder and inputs"""
        state = from_re1_temp_mach(1e7, 300.0, 2.0, air, sutherland)

        assert state.provenance["builder"] == "from_re1_temp_mach"
        assert state.provenance["inputs"]["re1"] == 1e7
        assert state.provenance["inputs"]["temp"] == 300.0
        assert state.provenance["inputs"]["mach"] == 2.0


# --------------------------------------------------
# tests for from_re1_pres_mach (solves for temperature)
# --------------------------------------------------


class TestFromRe1PresMach:
    """tests for from_re1_pres_mach - solves for temperature given re1, pres, mach"""

    def test_roundtrip(self, air, sutherland):
        """solve for temperature, verify re1 matches original"""
        pres = 101325.0
        mach = 2.0
        temp_original = 250.0

        re1 = _compute_re1(pres, temp_original, mach, air, sutherland)

        state = from_re1_pres_mach(re1, pres, mach, air, sutherland)

        assert state.temp == pytest.approx(temp_original, rel=1e-4)

    def test_cold_conditions(self, air, sutherland):
        """cold temperature target"""
        re1_target = 2e7
        pres = 50000.0
        mach = 3.0

        state = from_re1_pres_mach(
            re1_target, pres, mach, air, sutherland, temp_bounds=(100.0, 500.0)
        )

        assert state.re1 == pytest.approx(re1_target, rel=1e-4)

    def test_warm_conditions(self, air, sutherland):
        """warm temperature - use realistic re1 that's achievable"""
        pres = 101325.0
        mach = 1.5
        temp_original = 400.0

        re1 = _compute_re1(pres, temp_original, mach, air, sutherland)

        # note: re1 vs T is non-monotonic, so there may be multiple solutions
        # narrow the bounds to find the specific solution we want
        state = from_re1_pres_mach(re1, pres, mach, air, sutherland, temp_bounds=(300.0, 500.0))

        assert state.temp == pytest.approx(temp_original, rel=1e-4)


# --------------------------------------------------
# tests for from_re1_pres_stag_temp_stag (solves for mach)
# --------------------------------------------------


class TestFromRe1PresStag:
    """tests for from_re1_pres_stag_temp_stag - solves for mach

    note: re1 vs mach is non-monotonic - at low mach, re1 increases with M
    at high mach, the static pressure/temperature drop dominates and re1
    can decrease - solutions may not exist for all (re1, p_stag, T_stag) combos
    """

    def test_roundtrip(self, air, sutherland):
        """solve for mach, verify re1 matches original"""
        pres_stag = 5000000.0  # 5 MPa - high enough for solution
        temp_stag = 600.0
        mach_original = 3.0

        static = stag_to_stat(
            mach_original,
            pres_stag,
            temp_stag,
            gamma=air.gamma(temp_stag, pres_stag),
            r_gas=air.r_gas(temp_stag, pres_stag),
        )
        re1 = _compute_re1(static.pres, static.temp, mach_original, air, sutherland)

        state = from_re1_pres_stag_temp_stag(
            re1, pres_stag, temp_stag, air, sutherland, mach_bounds=(0.5, 8.0)
        )

        assert state.mach == pytest.approx(mach_original, rel=1e-3)

    def test_supersonic(self, air, sutherland):
        """supersonic mach number with realistic conditions"""
        pres_stag = 10e6  # 10 MPa
        temp_stag = 800.0
        mach_original = 4.0

        static = stag_to_stat(
            mach_original,
            pres_stag,
            temp_stag,
            gamma=air.gamma(temp_stag, pres_stag),
            r_gas=air.r_gas(temp_stag, pres_stag),
        )
        re1_target = _compute_re1(static.pres, static.temp, mach_original, air, sutherland)

        state = from_re1_pres_stag_temp_stag(
            re1_target, pres_stag, temp_stag, air, sutherland, mach_bounds=(1.0, 10.0)
        )

        assert state.mach == pytest.approx(mach_original, rel=1e-3)

    def test_hypersonic(self, air, sutherland):
        """hypersonic mach number"""
        pres_stag = 2e6
        temp_stag = 800.0
        re1_target = 1e6

        state = from_re1_pres_stag_temp_stag(
            re1_target, pres_stag, temp_stag, air, sutherland, mach_bounds=(0.1, 15.0)
        )

        assert state.re1 == pytest.approx(re1_target, rel=1e-4)

    # stagnation conditions of Mach 6 at 25 km (about 4.02 MPa, 1817 K) and the
    # re1 there; re1 at these stagnation conditions peaks near Mach 1.14
    PRES_STAG = 4.02491e6
    TEMP_STAG = 1816.73

    def _re1_at(self, mach, air, sutherland):
        """re1 at one Mach number for the stagnation conditions above"""
        static = stag_to_stat(
            mach,
            self.PRES_STAG,
            self.TEMP_STAG,
            gamma=air.gamma(self.TEMP_STAG, self.PRES_STAG),
            r_gas=air.r_gas(self.TEMP_STAG, self.PRES_STAG),
        )
        return _compute_re1(static.pres, static.temp, mach, air, sutherland)

    def test_peak_is_a_maximum(self, air, sutherland):
        """the peak found is larger than re1 just below and above its Mach number"""
        mach_peak, re1_peak = _find_re1_peak(
            lambda mach: self._re1_at(mach, air, sutherland), MACH_SEARCH_RANGE
        )

        assert 0.5 < mach_peak < 3.0
        assert re1_peak == pytest.approx(self._re1_at(mach_peak, air, sutherland), rel=1e-15)
        assert self._re1_at(0.999 * mach_peak, air, sutherland) < re1_peak
        assert self._re1_at(1.001 * mach_peak, air, sutherland) < re1_peak

    def test_default_is_high_mach_branch(self, air, sutherland):
        """without a Mach range the solution is on the high-Mach side of the peak"""
        re1_target = self._re1_at(6.0, air, sutherland)

        state = from_re1_pres_stag_temp_stag(
            re1_target, self.PRES_STAG, self.TEMP_STAG, air, sutherland
        )

        assert state.mach == pytest.approx(6.0, rel=1e-9)
        assert state.re1 == pytest.approx(re1_target, rel=1e-9)

    def test_low_mach_branch_with_range(self, air, sutherland):
        """a Mach range below the peak gives the other solution, with the same re1"""
        re1_target = self._re1_at(6.0, air, sutherland)
        mach_peak, _ = _find_re1_peak(
            lambda mach: self._re1_at(mach, air, sutherland), MACH_SEARCH_RANGE
        )

        state = from_re1_pres_stag_temp_stag(
            re1_target,
            self.PRES_STAG,
            self.TEMP_STAG,
            air,
            sutherland,
            mach_bounds=(MACH_SEARCH_RANGE[0], mach_peak),
        )

        assert state.mach < mach_peak
        assert state.re1 == pytest.approx(re1_target, rel=1e-9)

    def test_above_peak_raises_naming_the_peak(self, air, sutherland):
        """a target above the largest re1 names that re1 and its Mach number"""
        mach_peak, re1_peak = _find_re1_peak(
            lambda mach: self._re1_at(mach, air, sutherland), MACH_SEARCH_RANGE
        )

        with pytest.raises(ValueError) as error:
            from_re1_pres_stag_temp_stag(
                1.01 * re1_peak, self.PRES_STAG, self.TEMP_STAG, air, sutherland
            )

        message = str(error.value)
        assert "is above the largest re1" in message
        assert f"{re1_peak:.4g} 1/m at Mach {mach_peak:.4g}" in message

    def test_range_without_solution_raises(self, air, sutherland):
        """a given Mach range that does not bracket the target names the range"""
        re1_target = self._re1_at(6.0, air, sutherland)

        with pytest.raises(ValueError, match="is not reached between Mach 8 and 12"):
            from_re1_pres_stag_temp_stag(
                re1_target,
                self.PRES_STAG,
                self.TEMP_STAG,
                air,
                sutherland,
                mach_bounds=(8.0, 12.0),
            )


# --------------------------------------------------
# tests for from_mach_re1_atmosphere (solves for altitude)
# --------------------------------------------------


class TestFromMachRe1Atmosphere:
    """tests for from_mach_re1_atmosphere - solves for altitude given mach and re1"""

    @pytest.fixture
    def atm_model(self):
        return get_atmosphere_model("ussa76")

    def test_roundtrip(self, air, sutherland, atm_model):
        """solve for altitude, verify re1 matches original"""
        mach = 2.0
        altitude_original = 15000.0

        atm = atm_model(altitude_original)
        re1 = _compute_re1(atm.pres, atm.temp, mach, air, sutherland)

        state = from_mach_re1_atmosphere(re1, mach, air, sutherland)

        # verify re1 matches
        assert state.re1 == pytest.approx(re1, rel=1e-3)

    def test_sea_level_re1(self, air, sutherland, atm_model):
        """high re1 corresponds to low altitude"""
        mach = 0.8
        re1_target = 1e7

        state = from_mach_re1_atmosphere(re1_target, mach, air, sutherland)

        assert state.re1 == pytest.approx(re1_target, rel=1e-3)

    def test_high_altitude_re1(self, air, sutherland, atm_model):
        """low re1 corresponds to high altitude"""
        mach = 3.0
        re1_target = 1e5

        state = from_mach_re1_atmosphere(re1_target, mach, air, sutherland)

        assert state.re1 == pytest.approx(re1_target, rel=1e-3)

    def test_stratosphere(self, air, sutherland, atm_model):
        """find altitude in stratosphere"""
        mach = 2.5
        altitude_target = 25000.0

        atm = atm_model(altitude_target)
        re1 = _compute_re1(atm.pres, atm.temp, mach, air, sutherland)

        state = from_mach_re1_atmosphere(re1, mach, air, sutherland)

        # check the state produces the same re1
        assert state.re1 == pytest.approx(re1, rel=1e-3)


# --------------------------------------------------
# edge cases and error handling
# --------------------------------------------------


class TestBisectionEdgeCases:
    """test edge cases and error handling for bisection solvers"""

    def test_no_solution_raises(self, air, sutherland):
        """impossible re1 target should raise error"""
        # re1 that's way too high for the pressure bounds
        with pytest.raises(ValueError, match="No sign change"):
            from_re1_temp_mach(
                re1=1e20,  # impossibly high
                temp=300.0,
                mach=2.0,
                gas=air,
                transport=sutherland,
                pres_bounds=(100, 1e6),
            )

    def test_custom_bounds(self, air, sutherland):
        """custom pressure bounds for bisection search"""
        re1_target = 5e6
        temp = 300.0
        mach = 2.0

        state = from_re1_temp_mach(
            re1_target, temp, mach, air, sutherland, pres_bounds=(1000, 500000)
        )

        assert state.re1 == pytest.approx(re1_target, rel=1e-6)

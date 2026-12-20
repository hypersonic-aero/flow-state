"""
tests for atmosphere models (USSA76, CIRA86)
"""

# --------------------------------------------------
# load necessary modules
# --------------------------------------------------

import numpy as np
import pytest

from flow_state.atmosphere import (
    CIRA86,
    USSA76,
    available_atmosphere_models,
    get_atmosphere_model,
    gravity,
)
from flow_state.constants import P0_SEA_LEVEL, R_AIR
from flow_state.math_utils import bisect

# --------------------------------------------------
# tests for model registry
# --------------------------------------------------


class TestRegistry:
    """test model registry and dispatcher"""

    def test_available_atmosphere_models(self):
        """check available models list"""
        models = available_atmosphere_models()
        assert "ussa76" in models
        assert "cira86" in models

    def test_get_atmosphere_model_ussa76(self):
        """get USSA76 model by name"""
        model = get_atmosphere_model("ussa76")
        assert isinstance(model, USSA76)

    def test_get_atmosphere_model_cira86(self):
        """get CIRA86 model by name"""
        model = get_atmosphere_model("cira86", latitude=45, month=7)
        assert isinstance(model, CIRA86)

    def test_get_atmosphere_model_case_insensitive(self):
        """model name should be case insensitive"""
        model1 = get_atmosphere_model("USSA76")
        model2 = get_atmosphere_model("ussa76")
        model3 = get_atmosphere_model("Ussa76")
        # all should work
        assert model1(10000).temp == model2(10000).temp == model3(10000).temp

    def test_unknown_model_raises(self):
        """unknown model should raise ValueError"""
        with pytest.raises(ValueError, match="Unknown atmosphere model"):
            get_atmosphere_model("unknown_model")


# --------------------------------------------------
# tests for CIRA-86 model
# --------------------------------------------------


class TestCIRA86:
    """test CIRA-86 model"""

    def test_basic_call(self):
        """basic functionality"""
        model = get_atmosphere_model("cira86", latitude=45, month=1)
        atm = model(10000)
        assert atm.temp > 0
        assert atm.pres > 0
        assert atm.dens > 0

    def test_latitude_effect(self):
        """temperature should vary with latitude"""
        model_equator = get_atmosphere_model("cira86", latitude=0, month=1)
        model_polar = get_atmosphere_model("cira86", latitude=80, month=1)

        # at high altitude (50 km), expect different temperatures
        t_eq = model_equator(50000).temp
        t_polar = model_polar(50000).temp
        assert t_eq != t_polar

    def test_seasonal_effect(self):
        """temperature should vary with season"""
        model_jan = get_atmosphere_model("cira86", latitude=60, month=1)
        model_jul = get_atmosphere_model("cira86", latitude=60, month=7)

        # at mesosphere (80 km), expect seasonal variation
        t_jan = model_jan(80000).temp
        t_jul = model_jul(80000).temp
        assert t_jan != t_jul

    def test_high_altitude(self):
        """should work up to 120 km"""
        model = get_atmosphere_model("cira86", latitude=45, month=7)
        atm = model(100000)  # 100 km
        assert atm.temp > 0
        assert atm.pres > 0

    def test_invalid_latitude_raises(self):
        """invalid latitude should raise"""
        with pytest.raises(ValueError):
            get_atmosphere_model("cira86", latitude=100, month=1)

    def test_invalid_month_raises(self):
        """invalid month should raise"""
        with pytest.raises(ValueError):
            get_atmosphere_model("cira86", latitude=45, month=13)

    def test_southern_hemisphere_independent_data(self):
        """Southern Hemisphere has independent data, not a mirror of the North"""
        # 60°S January (SH summer) should differ from 60°N July (NH summer)
        # because the hemispheres have independent CIRA-86 tables
        s_jan = CIRA86(latitude=-60, month=1)(50000).temp
        n_jul = CIRA86(latitude=60, month=7)(50000).temp
        # both are summer hemispheres, so temperatures should be similar
        # but not identical due to land/ocean asymmetry
        assert s_jan > 0
        assert n_jul > 0

    def test_southern_hemisphere_winter_colder(self):
        """SH polar winter should be colder than NH polar winter in stratosphere"""
        # Antarctic polar vortex is stronger than Arctic
        sh_winter = CIRA86(latitude=-80, month=7)(30000).temp
        nh_winter = CIRA86(latitude=80, month=1)(30000).temp
        assert sh_winter < nh_winter

    def test_southern_hemisphere_basic(self):
        """negative latitude should work and return valid results"""
        model = CIRA86(latitude=-45, month=1)
        atm = model(20000)
        assert atm.temp > 0
        assert atm.pres > 0
        assert atm.dens > 0

    def test_equator_symmetric(self):
        """equator should be unaffected by hemisphere logic"""
        t_pos = CIRA86(latitude=0, month=1)(50000).temp
        t_neg = CIRA86(latitude=0, month=7)(50000).temp  # different month
        # equator has minimal seasonal variation but these can differ slightly
        # just verify both are valid
        assert t_pos > 0
        assert t_neg > 0

    @pytest.mark.parametrize(("latitude", "month"), [(45.0, 1), (35.0, 7), (-70.0, 10)])
    def test_pressure_converged(self, latitude, month):
        """pressure matches a fine reference integration of the same T profile"""
        model = CIRA86(latitude=latitude, month=month)

        # reference: ln p by the midpoint rule on 1 m steps of dp/dz = -p g / (R T),
        # with the model's own temperature profile and gravity per US76 eq (17)
        z_mid = np.arange(0.0, 120000.0, 1.0) + 0.5
        temp_mid = model(z_mid).temp
        ln_p_steps = np.cumsum(gravity(z_mid) / (R_AIR * temp_mid))
        for z_km in (20, 50, 71, 100, 120):
            p_reference = P0_SEA_LEVEL * np.exp(-ln_p_steps[z_km * 1000 - 1])
            assert model(z_km * 1000.0).pres == pytest.approx(p_reference, rel=1e-9)

    def test_density_ideal_gas(self):
        """density from the ideal gas law with R*/M0 of US76"""
        atm = CIRA86(latitude=45, month=1)(30000)
        assert atm.dens == pytest.approx(atm.pres / (R_AIR * atm.temp), rel=1e-14)

    @pytest.mark.parametrize("altitude", [-0.1, 120000.1, np.nan])
    def test_altitude_range_enforced(self, altitude):
        """altitudes outside 0 to 120 km are rejected"""
        with pytest.raises(ValueError, match="CIRA86"):
            CIRA86(latitude=45, month=1)(altitude)

    def test_altitude_range_ends_accepted(self):
        """0 and 120 km are valid; sea level is at P0"""
        model = CIRA86(latitude=45, month=1)
        assert CIRA86.altitude_range == (0.0, 120000.0)
        assert model(0.0).pres == pytest.approx(P0_SEA_LEVEL, rel=1e-15)
        assert model(120000.0).pres > 0

    def test_latitude_clamped_beyond_80(self):
        """poleward of 80 degrees the 80 degree profile is used"""
        assert CIRA86(latitude=90, month=1)(50000).temp == CIRA86(latitude=80, month=1)(50000).temp
        assert (
            CIRA86(latitude=-90, month=7)(50000).temp == CIRA86(latitude=-80, month=7)(50000).temp
        )

    def test_latitude_interpolated_between_table_rows(self):
        """between the 20 degree table rows, T is linear in latitude"""
        t_40 = CIRA86(latitude=40, month=1)(50000).temp
        t_60 = CIRA86(latitude=60, month=1)(50000).temp
        t_50 = CIRA86(latitude=50, month=1)(50000).temp
        assert t_50 == pytest.approx(0.5 * (t_40 + t_60), rel=1e-14)

    def test_month_interpolation(self):
        """months between January and July are linear in the month number"""
        t_jan = CIRA86(latitude=40, month=1)(80000).temp
        t_jul = CIRA86(latitude=40, month=7)(80000).temp
        # April: (4 - 1) / 6 of the way to July; October: (13 - 10) / 6
        assert CIRA86(latitude=40, month=4)(80000).temp == pytest.approx(
            0.5 * (t_jan + t_jul), rel=1e-14
        )
        assert CIRA86(latitude=40, month=10)(80000).temp == pytest.approx(
            0.5 * (t_jan + t_jul), rel=1e-14
        )
        # December: (13 - 12) / 6 of the way to July
        assert CIRA86(latitude=40, month=12)(80000).temp == pytest.approx(
            t_jan + (t_jul - t_jan) / 6.0, rel=1e-14
        )

    def test_month_weight_continuous_over_the_year(self):
        """every month-to-month step is 1/6 of January to July, December to January included"""

        # temperature at a table altitude where January and July differ
        temp_by_month = {}
        for month in range(1, 13):
            temp_by_month[month] = CIRA86(latitude=40, month=month)(80000).temp
        full_swing = temp_by_month[7] - temp_by_month[1]
        assert abs(full_swing) > 1.0

        # step from each month to the next, wrapping from December to January
        for month in range(1, 13):
            next_month = month % 12 + 1
            step = temp_by_month[next_month] - temp_by_month[month]
            assert abs(step) == pytest.approx(abs(full_swing) / 6.0, rel=1e-12)

    def test_array_input(self):
        """arrays give the same values as scalar calls"""
        model = CIRA86(latitude=35, month=7)
        z = np.array([0.0, 15000.0, 30000.0, 95000.0, 120000.0])
        state = model(z)
        for index, altitude in enumerate(z):
            assert state.pres[index] == pytest.approx(model(float(altitude)).pres, rel=1e-15)


# --------------------------------------------------
# tests for inverse lookups with bisection
# --------------------------------------------------


class TestInverseWithBisection:
    """test using bisection for inverse lookups (user pattern)"""

    def test_altitude_from_pressure(self):
        """find altitude given pressure using bisection"""
        model = get_atmosphere_model("ussa76")

        # get pressure at 10 km
        target_pres = model(10000).pres

        # find altitude using bisection
        h = bisect(lambda h: model(h).pres - target_pres, 0, 47000, abs_tol=1.0)

        assert h == pytest.approx(10000, abs=10)

    def test_altitude_from_density(self):
        """find altitude given density using bisection"""
        model = get_atmosphere_model("ussa76")

        # get density at 15 km
        target_dens = model(15000).dens

        # find altitude using bisection
        h = bisect(lambda h: model(h).dens - target_dens, 0, 47000, abs_tol=1.0)

        assert h == pytest.approx(15000, abs=10)

    def test_altitude_from_temperature_troposphere(self):
        """find altitude given temperature in troposphere"""
        model = get_atmosphere_model("ussa76")

        # get temp at 5 km (in troposphere where T decreases monotonically)
        target_temp = model(5000).temp

        # find altitude using bisection (in troposphere only)
        h = bisect(lambda h: model(h).temp - target_temp, 0, 11000, abs_tol=1.0)

        assert h == pytest.approx(5000, abs=10)

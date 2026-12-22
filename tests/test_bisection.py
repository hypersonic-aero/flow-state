"""
tests for bisection root finding (flow_state.math_utils.bisect)
"""

# --------------------------------------------------
# load necessary modules
# --------------------------------------------------

import pytest
from atmosphere_models import get_atmosphere_model

from flow_state.math_utils import bisect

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

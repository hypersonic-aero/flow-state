"""
tests for transport models (viscosity laws)
"""

# --------------------------------------------------
# load necessary modules
# --------------------------------------------------

import math

import pytest

from flow_state.transport import (
    Keyes,
    PowerLaw,
    Sutherland,
    SutherlandBlended,
    SutherlandLowTemp,
    transport_model_from_dict,
    transport_model_to_spec,
)
from flow_state.transport.registry import available_transport_models, get_transport_model

# --------------------------------------------------
# tests for sutherland viscosity model
# --------------------------------------------------


class TestSutherland:
    """test Sutherland viscosity model"""

    def test_air_defaults(self) -> None:
        """air preset has reasonable values"""
        air = Sutherland.air()
        assert air.mu_ref == pytest.approx(1.716e-5, rel=0.01)
        assert air.T_ref == pytest.approx(273.15, rel=0.01)
        assert air.S == pytest.approx(110.4, rel=0.01)
        assert air.model_type == "sutherland"

    def test_nitrogen_defaults(self) -> None:
        """nitrogen preset has reasonable values"""
        n2 = Sutherland.nitrogen()
        assert n2.mu_ref == pytest.approx(1.663e-5, rel=0.01)
        assert n2.T_ref == pytest.approx(273.15, rel=0.01)
        assert n2.S == pytest.approx(106.7, rel=0.05)  # looser tolerance, values vary in literature
        assert n2.model_type == "sutherland"

    def test_custom_model(self) -> None:
        """custom model creation"""
        custom = Sutherland.custom(
            mu_ref=1.8e-5,
            T_ref=300.0,
            S=120.0,
        )
        assert custom.mu_ref == 1.8e-5
        assert custom.T_ref == 300.0
        assert custom.S == 120.0

    def test_mu_at_reference_temperature(self) -> None:
        """mu(T_ref) returns mu_ref"""
        air = Sutherland.air()
        mu = air.mu(temp=273.15)
        # at reference temperature, should get reference viscosity
        assert mu == pytest.approx(air.mu_ref, rel=1e-6)

    def test_mu_at_300K_air(self) -> None:
        """viscosity at 300 K for air ≈ 1.85e-5 Pa·s"""
        air = Sutherland.air()
        mu = air.mu(temp=300.0)
        # order of magnitude check
        assert 1e-6 < mu < 1e-4
        # more specific check (literature: ~1.85e-5 Pa·s)
        assert mu == pytest.approx(1.85e-5, rel=0.05)

    def test_mu_at_200K_air(self) -> None:
        """viscosity at 200 K for air ≈ 1.33e-5 Pa·s"""
        air = Sutherland.air()
        mu = air.mu(temp=200.0)
        # should be positive and reasonable
        assert 1e-6 < mu < 1e-4
        # should be less than mu at 300 K
        mu_300 = air.mu(temp=300.0)
        assert mu < mu_300

    def test_mu_increases_with_temperature(self) -> None:
        """viscosity increases with temperature"""
        air = Sutherland.air()
        temps = [200, 300, 400, 500, 600]
        mus = [air.mu(T) for T in temps]
        # each mu should be greater than the previous
        for i in range(1, len(mus)):
            assert mus[i] > mus[i - 1]

    def test_dmudt_finite_difference(self) -> None:
        """dmudt matches finite difference approximation"""
        air = Sutherland.air()
        T = 300.0
        dT = 0.01
        # finite difference
        dmudt_fd = (air.mu(T + dT) - air.mu(T - dT)) / (2 * dT)
        # analytical
        dmudt_analytical = air.dmudt(T)
        assert dmudt_analytical == pytest.approx(dmudt_fd, rel=1e-5)

    def test_dmudt_positive(self) -> None:
        """dmudt is positive (viscosity increases with temperature)"""
        air = Sutherland.air()
        for T in [200, 300, 400, 500]:
            assert air.dmudt(T) > 0

    def test_mu_negative_temperature_raises(self) -> None:
        """negative temperature raises ValueError"""
        air = Sutherland.air()
        with pytest.raises(ValueError, match="positive"):
            air.mu(temp=-100)

    def test_mu_zero_temperature_raises(self) -> None:
        """zero temperature raises ValueError"""
        air = Sutherland.air()
        with pytest.raises(ValueError, match="positive"):
            air.mu(temp=0)

    def test_nu_calculation(self) -> None:
        """kinematic viscosity calculation"""
        air = Sutherland.air()
        T = 300.0
        rho = 1.177  # approximate air density at 300 K, 1 atm

        mu = air.mu(T)
        nu = air.nu(T, rho)

        # nu = mu / rho
        assert nu == pytest.approx(mu / rho, rel=1e-6)

    def test_nu_negative_density_raises(self) -> None:
        """negative density raises ValueError"""
        air = Sutherland.air()
        with pytest.raises(ValueError, match="positive"):
            air.nu(temp=300, dens=-1.0)


# --------------------------------------------------
# tests for low-temperature corrected sutherland
# --------------------------------------------------


class TestSutherlandLowTemp:
    """test low-temperature corrected Sutherland model"""

    def test_air_preset(self) -> None:
        """air preset creation"""
        model = SutherlandLowTemp.air()
        assert model.model_type == "sutherland_low_temp"

    def test_high_temp_matches_standard(self) -> None:
        """above T2, matches standard Sutherland"""
        low_temp = SutherlandLowTemp.air()
        Sutherland.air()

        # at 300 K (well above T2=110.4 K)
        T = 300.0
        mu_low = low_temp.mu(T)
        # standard Sutherland formula: c1 * T^1.5 / (T + S)
        mu_std = low_temp.c1 * T**1.5 / (T + low_temp.S)

        assert mu_low == pytest.approx(mu_std, rel=1e-6)

    def test_linear_region(self) -> None:
        """between T1 and T2, viscosity is linear"""
        model = SutherlandLowTemp.air()

        T1, T2 = 50.0, 80.0  # both in linear region
        mu1 = model.mu(T1)
        mu2 = model.mu(T2)

        # should be linear: mu = c2 * T
        assert mu1 == pytest.approx(model.c2 * T1, rel=1e-6)
        assert mu2 == pytest.approx(model.c2 * T2, rel=1e-6)

    def test_frozen_below_T1(self) -> None:
        """below T1, viscosity is constant"""
        model = SutherlandLowTemp.air()

        T_low = 20.0  # below T1=40 K
        mu = model.mu(T_low)

        # should be frozen at T1 value
        expected = model.c2 * model.T1
        assert mu == pytest.approx(expected, rel=1e-6)

    def test_continuity_at_T2(self) -> None:
        """check continuity at T2 boundary"""
        model = SutherlandLowTemp.air()

        # T2 itself belongs to the linear branch, the next float above it to
        # the Sutherland branch; stepping one float isolates a jump from the
        # slope of mu (over 2e-9 K, mu itself changes by ~2e-11 relative)
        T_above = math.nextafter(model.T2, math.inf)
        mu_below = model.mu(model.T2)
        mu_above = model.mu(T_above)

        # should be continuous to round-off
        assert abs(mu_above - mu_below) / mu_below < 1e-12

    def test_continuity_at_T1(self) -> None:
        """check continuity at T1 boundary"""
        model = SutherlandLowTemp.air()

        # the next float below T1 belongs to the constant branch,
        # T1 itself to the linear branch
        T_below = math.nextafter(model.T1, -math.inf)
        mu_below = model.mu(T_below)
        mu_above = model.mu(model.T1)

        # should be continuous to round-off
        assert abs(mu_above - mu_below) / mu_below < 1e-12

    def test_default_c2_from_continuity(self) -> None:
        """default c2 is the slope that makes mu continuous at T2"""
        model = SutherlandLowTemp.air()

        # c2 * T2 = c1 * T2**1.5 / (T2 + S)
        c2_expected = model.c1 * math.sqrt(model.T2) / (model.T2 + model.S)

        # equal to machine precision (pytest.approx would add abs=1e-12,
        # far larger than c2 itself, so compare the relative difference)
        assert abs(model.c2 - c2_expected) / c2_expected < 1e-15
        assert model.c2 == pytest.approx(6.9381389247e-8, rel=1e-10, abs=0.0)

    def test_default_c2_follows_user_parameters(self) -> None:
        """without c2, continuity at T2 holds for user c1, S and T2"""
        model = SutherlandLowTemp(c1=1.5e-6, S=120.0, T2=100.0)

        # linear branch at T2 against Sutherland branch just above it
        T_above = math.nextafter(model.T2, math.inf)
        mu_below = model.mu(model.T2)
        mu_above = model.mu(T_above)

        assert abs(mu_above - mu_below) / mu_below < 1e-12

    def test_user_c2_used_as_given(self) -> None:
        """an explicit c2 is used as given, even if it breaks continuity"""
        c2_user = 7.0e-8
        model = SutherlandLowTemp(c2=c2_user)
        model_from_factory = get_transport_model("sutherland_low_temp", c2=c2_user)

        # stored and used unchanged
        assert model.c2 == c2_user
        assert model_from_factory.c2 == c2_user
        assert model.mu(75.0) == c2_user * 75.0
        assert model.dmudt(75.0) == c2_user

    def test_dmudt_switch_points(self) -> None:
        """dmudt at T1 and T2 returns the linear branch value c2"""
        model = SutherlandLowTemp.air()

        assert model.dmudt(model.T1) == model.c2
        assert model.dmudt(model.T2) == model.c2

    def test_dmudt_continuous_at_T2(self) -> None:
        """with T2 = S, the default line is tangent to Sutherland at T2"""
        model = SutherlandLowTemp.air()

        # Sutherland derivative just above T2 against the linear slope c2
        T_above = math.nextafter(model.T2, math.inf)
        dmudt_above = model.dmudt(T_above)

        assert abs(dmudt_above - model.c2) / model.c2 < 1e-12

    @pytest.mark.parametrize(
        ("temp", "branch"),
        [
            (20.0, "constant"),
            (75.0, "linear"),
            (300.0, "sutherland"),
        ],
    )
    def test_dmudt_matches_finite_difference(self, temp: float, branch: str) -> None:
        """dmudt matches a central difference of mu on each branch"""
        model = SutherlandLowTemp.air()

        # central difference with a step well inside each branch
        step = 1.0e-3
        mu_plus = model.mu(temp + step)
        mu_minus = model.mu(temp - step)
        dmudt_fd = (mu_plus - mu_minus) / (2.0 * step)

        # tolerance relative to c2, the scale of dmu/dT on all branches
        # (the constant branch has dmu/dT = 0, so a pure relative check fails)
        dmudt_exact = model.dmudt(temp)
        assert abs(dmudt_exact - dmudt_fd) < 1e-7 * model.c2, branch


# --------------------------------------------------
# tests for blended sutherland model
# --------------------------------------------------


class TestSutherlandBlended:
    """test blended Sutherland model"""

    def test_air_preset(self) -> None:
        """air preset creation"""
        model = SutherlandBlended.air()
        assert model.model_type == "sutherland_blended"

    def test_high_temp_standard_sutherland(self) -> None:
        """above 130 K, matches standard Sutherland"""
        model = SutherlandBlended.air()

        T = 300.0
        mu = model.mu(T)
        expected = model.c1 * T**1.5 / (T + model.S)

        assert mu == pytest.approx(expected, rel=1e-6)

    def test_low_temp_linear(self) -> None:
        """below 100 K, is linear"""
        model = SutherlandBlended.air()

        T = 80.0
        mu = model.mu(T)
        expected = model.c2 * T

        assert mu == pytest.approx(expected, rel=1e-6)

    def test_blend_region_smooth(self) -> None:
        """blend region (100-130 K) is smooth"""
        model = SutherlandBlended.air()

        temps = [100, 105, 110, 115, 120, 125, 130]
        mus = [model.mu(T) for T in temps]

        # should be monotonically increasing
        for i in range(1, len(mus)):
            assert mus[i] > mus[i - 1]

    def test_default_c2_tangent_slope(self) -> None:
        """default c2 is the slope of the line tangent to Sutherland at T = S"""
        model = SutherlandBlended.air()

        # c2 = c1 * sqrt(S) / (2 * S), the same value as the
        # low-temperature model's default (there T2 = S)
        c2_expected = model.c1 * math.sqrt(model.S) / (2.0 * model.S)

        # equal to machine precision (pytest.approx would add abs=1e-12,
        # far larger than c2 itself, so compare the relative difference)
        assert abs(model.c2 - c2_expected) / c2_expected < 1e-15
        assert model.c2 == SutherlandLowTemp.air().c2

    @pytest.mark.parametrize("T_switch", [100.0, 130.0])
    def test_continuity_at_switch(self, T_switch: float) -> None:
        """mu and dmudt are continuous at 100 K and 130 K"""
        model = SutherlandBlended.air()

        # T_switch itself belongs to the lower branch,
        # the next float above it to the upper branch
        T_above = math.nextafter(T_switch, math.inf)
        mu_below = model.mu(T_switch)
        mu_above = model.mu(T_above)
        dmudt_below = model.dmudt(T_switch)
        dmudt_above = model.dmudt(T_above)

        # continuous up to the rounding of the stored polynomial
        # coefficients (about 1e-7 relative)
        assert abs(mu_above - mu_below) / mu_below < 1e-6
        assert abs(dmudt_above - dmudt_below) / dmudt_below < 1e-6

    def test_user_c2_used_as_given(self) -> None:
        """an explicit c2 is used as given, even if it breaks continuity"""
        c2_user = 7.0e-8
        model = SutherlandBlended(c2=c2_user)

        # stored and used unchanged on the linear branch
        assert model.c2 == c2_user
        assert model.mu(80.0) == c2_user * 80.0
        assert model.dmudt(80.0) == c2_user


# --------------------------------------------------
# tests for keyes viscosity law
# --------------------------------------------------


class TestKeyes:
    """test Keyes viscosity law"""

    def test_air_preset(self) -> None:
        """air preset has correct coefficients"""
        model = Keyes.air()
        assert model.a0 == pytest.approx(1.488e-6, rel=0.01)
        assert model.a1 == pytest.approx(122.1, rel=0.01)
        assert model.a2 == pytest.approx(5.0, rel=0.01)

    def test_nitrogen_preset(self) -> None:
        """nitrogen preset has correct coefficients"""
        model = Keyes.nitrogen()
        assert model.a0 == pytest.approx(1.418e-6, rel=0.01)
        assert model.a1 == pytest.approx(116.4, rel=0.01)
        assert model.a2 == pytest.approx(5.0, rel=0.01)

    def test_mu_increases_with_temperature(self) -> None:
        """viscosity increases with temperature"""
        model = Keyes.air()

        temps = [200, 400, 600, 800, 1000]
        mus = [model.mu(T) for T in temps]

        for i in range(1, len(mus)):
            assert mus[i] > mus[i - 1]

    def test_reasonable_values_at_300K(self) -> None:
        """reasonable viscosity at 300 K"""
        model = Keyes.air()
        mu = model.mu(300.0)

        # should be same order as Sutherland (~1.8e-5)
        assert 1e-5 < mu < 3e-5

    def test_high_temperature(self) -> None:
        """at high temperature (hypersonic regime)"""
        model = Keyes.air()
        mu = model.mu(2000.0)

        # should still be reasonable
        assert 1e-5 < mu < 1e-4


# --------------------------------------------------
# tests for power-law viscosity model
# --------------------------------------------------


class TestPowerLaw:
    """test power-law viscosity model"""

    def test_air_preset(self) -> None:
        """air preset with default exponent"""
        model = PowerLaw.air()
        assert model.m == pytest.approx(0.76, rel=0.01)

    def test_custom_exponent(self) -> None:
        """air preset with custom exponent"""
        model = PowerLaw.air(m=0.7)
        assert model.m == pytest.approx(0.7, rel=0.01)

    def test_mu_at_reference(self) -> None:
        """at T_ref, get mu_ref"""
        model = PowerLaw.air()
        mu = model.mu(model.T_ref)
        assert mu == pytest.approx(model.mu_ref, rel=1e-6)

    def test_power_law_scaling(self) -> None:
        """power-law scaling"""
        model = PowerLaw.air(m=0.75)

        T1 = 200.0
        T2 = 400.0

        mu1 = model.mu(T1)
        mu2 = model.mu(T2)

        # mu2/mu1 should equal (T2/T1)^m
        expected_ratio = (T2 / T1) ** model.m
        assert (mu2 / mu1) == pytest.approx(expected_ratio, rel=1e-6)

    def test_dmudt_finite_difference(self) -> None:
        """dmudt matches finite difference"""
        model = PowerLaw.air()
        T = 300.0
        dT = 0.01
        dmudt_fd = (model.mu(T + dT) - model.mu(T - dT)) / (2 * dT)
        assert model.dmudt(T) == pytest.approx(dmudt_fd, rel=1e-4)

    def test_nu_calculation(self) -> None:
        """kinematic viscosity = mu / rho"""
        model = PowerLaw.air()
        mu = model.mu(300.0)
        nu = model.nu(300.0, 1.177)
        assert nu == pytest.approx(mu / 1.177, rel=1e-6)

    def test_mu_negative_temperature_raises(self) -> None:
        """negative temperature raises ValueError"""
        model = PowerLaw.air()
        with pytest.raises(ValueError, match="positive"):
            model.mu(-100)

    def test_dmudt_negative_temperature_raises(self) -> None:
        """negative temperature raises ValueError for dmudt"""
        model = PowerLaw.air()
        with pytest.raises(ValueError, match="positive"):
            model.dmudt(-100)

    def test_nu_negative_density_raises(self) -> None:
        """negative density raises ValueError"""
        model = PowerLaw.air()
        with pytest.raises(ValueError, match="positive"):
            model.nu(300.0, -1.0)


# --------------------------------------------------
# tests for keyes - additional coverage
# --------------------------------------------------


class TestKeyesAdditional:
    """additional tests for Keyes viscosity law"""

    def test_dmudt_finite_difference(self) -> None:
        """dmudt matches finite difference"""
        model = Keyes.air()
        T = 500.0
        dT = 0.01
        dmudt_fd = (model.mu(T + dT) - model.mu(T - dT)) / (2 * dT)
        assert model.dmudt(T) == pytest.approx(dmudt_fd, rel=1e-4)

    def test_nu_calculation(self) -> None:
        """kinematic viscosity = mu / rho"""
        model = Keyes.air()
        mu = model.mu(300.0)
        nu = model.nu(300.0, 1.177)
        assert nu == pytest.approx(mu / 1.177, rel=1e-6)

    def test_mu_negative_temperature_raises(self) -> None:
        """negative temperature raises ValueError"""
        model = Keyes.air()
        with pytest.raises(ValueError, match="positive"):
            model.mu(-100)

    def test_dmudt_negative_temperature_raises(self) -> None:
        """negative temperature raises ValueError for dmudt"""
        model = Keyes.air()
        with pytest.raises(ValueError, match="positive"):
            model.dmudt(-100)

    def test_nu_negative_density_raises(self) -> None:
        """negative density raises ValueError"""
        model = Keyes.air()
        with pytest.raises(ValueError, match="positive"):
            model.nu(300.0, -1.0)


# --------------------------------------------------
# tests for transport registry
# --------------------------------------------------


class TestTransportRegistry:
    """tests for model registry and factory"""

    def test_get_sutherland(self) -> None:
        """get sutherland model by name"""
        model = get_transport_model("sutherland")
        assert isinstance(model, Sutherland)

    def test_get_keyes(self) -> None:
        """get keyes model by name"""
        model = get_transport_model("keyes")
        assert isinstance(model, Keyes)

    def test_get_power_law(self) -> None:
        """get power_law model by name"""
        model = get_transport_model("power_law")
        assert isinstance(model, PowerLaw)

    def test_case_insensitive(self) -> None:
        """model lookup is case-insensitive"""
        model = get_transport_model("Sutherland")
        assert isinstance(model, Sutherland)

    def test_unknown_model_raises(self) -> None:
        """unknown model name raises ValueError"""
        with pytest.raises(ValueError, match="Unknown"):
            get_transport_model("nonexistent_model")

    def test_custom_kwargs(self) -> None:
        """pass custom kwargs to constructor"""
        model = get_transport_model("power_law", mu_ref=1.5e-5, T_ref=250.0, m=0.8)
        assert model.mu_ref == 1.5e-5
        assert model.T_ref == 250.0
        assert model.m == 0.8

    def test_available_models(self) -> None:
        """list available models"""
        models = available_transport_models()
        assert "sutherland" in models
        assert "keyes" in models
        assert "power_law" in models
        assert len(models) >= 5


# --------------------------------------------------
# transport model serialization tests
# --------------------------------------------------
@pytest.mark.parametrize(
    "model",
    [
        Sutherland.air(),
        Sutherland.nitrogen(),
        Keyes.air(),
        Keyes.nitrogen(),
        PowerLaw.air(),
        SutherlandLowTemp.air(),
        SutherlandBlended.air(),
        Sutherland.custom(1.8e-5, 300.0, 120.0),
    ],
)
def test_transport_model_round_trip(model) -> None:
    """Serialized transport specifications should reconstruct exact models."""

    # serialize and reconstruct the transport model
    spec_dict = transport_model_to_spec(model).to_dict()
    reconstructed_model = transport_model_from_dict(spec_dict)

    # check model metadata and viscosity behavior
    assert reconstructed_model.model_type == model.model_type
    assert reconstructed_model.mu(300.0) == pytest.approx(model.mu(300.0))


def test_sutherland_air_transport_spec_schema() -> None:
    """Sutherland air should use the canonical type/parameters schema."""

    # serialize the standard air model
    spec_dict = transport_model_to_spec(Sutherland.air()).to_dict()

    # check the complete public schema
    assert spec_dict == {
        "type": "sutherland",
        "parameters": {
            "mu_ref": 1.716e-5,
            "T_ref": 273.15,
            "S": 110.4,
        },
    }

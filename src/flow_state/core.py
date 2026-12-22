"""
FlowState dataclass - the central data structure for flow conditions.
"""

# --------------------------------------------------
# load necessary modules
# --------------------------------------------------

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from gas_models.transport import TransportSpec

from flow_state.turbulence import KolmogorovScales, TaylorScales

# --------------------------------------------------
# SI units for each field (used by FlowState.to_dict)
# dimensionless quantities use "-" as the unit
# --------------------------------------------------

_UNITS: dict[str, str] = {
    # static conditions
    "pres": "Pa",
    "temp": "K",
    "dens": "kg/m^3",
    "a": "m/s",
    # flow kinematics
    "mach": "-",
    "uvel": "m/s",
    # transport
    "mu": "Pa*s",
    "nu": "m^2/s",
    "re1": "1/m",
    # gas properties
    "cp": "J/(kg*K)",
    "cv": "J/(kg*K)",
    "gamma": "-",
    "r_gas": "J/(kg*K)",
    "pr": "-",
    # reference scales
    "lref": "m",
    "tref": "s",
    # stagnation conditions
    "pres_stag": "Pa",
    "temp_stag": "K",
    "dens_stag": "kg/m^3",
    "enth_stag": "J/kg",
    # atmosphere
    "altitude": "m",
    # kolmogorov scales
    "eta": "m",
    "tau": "s",
    "vel": "m/s",
    # taylor scales
    "lmbda": "m",
    "re_lambda": "-",
}


# --------------------------------------------------
# FlowState dataclass
#
# this is the central data structure for flow_state
# it holds all computed flow properties in SI units
# --------------------------------------------------


@dataclass(slots=True)
class FlowState:
    """
    Complete flow state representation.

    All quantities are in SI units; a field is None where the inputs do not
    give it (no velocity, no transport model, no atmosphere).

    Attributes:
        gas_model: Name of the gas model ("air", "nitrogen", ...)
        transport_model: Viscosity model as a spec (type and parameters)
        pres: Static pressure [Pa]
        temp: Static temperature [K]
        dens: Density [kg/m^3]
        a: Speed of sound [m/s]
        mach: Mach number [-]
        uvel: Velocity [m/s]
        mu: Dynamic viscosity [Pa*s]
        nu: Kinematic viscosity [m^2/s]
        cp: Specific heat at constant pressure [J/(kg K)]
        cv: Specific heat at constant volume [J/(kg K)]
        gamma: Ratio of specific heats [-]
        r_gas: Specific gas constant [J/(kg K)]
        pr: Prandtl number [-]
        re1: Unit Reynolds number [1/m]
        lref: Reference length scale [m]
        tref: Reference time scale lref / uvel [s]
        pres_stag: Stagnation pressure [Pa]
        temp_stag: Stagnation temperature [K]
        dens_stag: Stagnation density [kg/m^3]
        enth_stag: Stagnation enthalpy [J/kg]
        kolmogorov: Kolmogorov turbulence scales
        taylor: Taylor microscale and its Reynolds number
        altitude: Geometric altitude [m], for states from an atmosphere model
        atmosphere_model: Name of the atmosphere model used
        notes: Free text stored with the state
        provenance: Builder, inputs and metadata the state was made from
    """

    # --------------------------------------------------
    # dataclass fields
    # --------------------------------------------------

    # model definitions
    gas_model: str
    transport_model: TransportSpec | None

    # thermodynamic state
    pres: float
    temp: float
    dens: float
    a: float

    # flow kinematics (optional - may be None if not specified)
    mach: float | None
    uvel: float | None

    # transport properties (optional - None if no transport model)
    mu: float | None
    nu: float | None

    # gas properties
    cp: float
    cv: float
    gamma: float
    r_gas: float
    pr: float | None = None
    re1: float | None = None

    # reference length scale (for turbulence scales)
    lref: float = 1.0
    # reference time scale [s] = lref / uvel
    tref: float | None = None

    # stagnation (total) conditions - computed from static + Mach via isentropic relations
    pres_stag: float | None = None
    temp_stag: float | None = None
    dens_stag: float | None = None
    enth_stag: float | None = None

    # turbulence scales - computed from transport + lref
    kolmogorov: KolmogorovScales | None = None
    taylor: TaylorScales | None = None

    # atmosphere (for atmospheric flight cases)
    altitude: float | None = None
    atmosphere_model: str | None = None

    # optional fields
    notes: str | None = None
    provenance: dict[str, Any] | None = None

    # --------------------------------------------------
    # string representation
    # --------------------------------------------------

    def __str__(self) -> str:
        """
        Return a human-readable summary.

        Returns:
            The multi-line summary of flow_state.io.summary.
        """

        # imported here: flow_state.io.print_summary imports this module, so a
        # top-level import would be circular
        from flow_state.io.print_summary import summary

        text = summary(self)

        return text

    def __repr__(self) -> str:
        """
        Return a concise representation for debugging.

        Returns:
            Mach number, altitude (for flight states), pressure, temperature
            and unit Reynolds number (when known) in one line.
        """

        # the always-present values, with altitude and re1 where known
        parts = [f"FlowState(mach={self.mach}"]
        if self.altitude is not None:
            parts.append(f"altitude={self.altitude:.0f}")
        parts.append(f"pres={self.pres:.4g}")
        parts.append(f"temp={self.temp:.1f}")
        if self.re1 is not None:
            parts.append(f"re1={self.re1:.3g}")
        representation = ", ".join(parts) + ")"

        return representation

    # --------------------------------------------------
    # serialization methods
    #
    # to_dict() converts the FlowState dataclass to a plain Python dictionary
    # this is needed because:
    # - json.dumps() cannot directly serialize a dataclass
    # - NamedTuples (kolmogorov, taylor) need to be converted to dicts
    #
    # each numeric value is output as [value, "unit"] for downstream safety
    # dimensionless quantities use "-" as the unit
    #
    # to_json() wraps to_dict() and returns a JSON string
    # --------------------------------------------------

    def _with_unit(self, key: str, value: float | None) -> list | None:
        """
        Pair a value with its SI unit for serialization.

        Args:
            key: Field name, a key of _UNITS.
            value: The field's value, or None.

        Returns:
            [value, unit], or None if value is None.
        """

        # a missing value stays None; any other gets its unit
        if value is None:
            pair = None
        else:
            pair = [value, _UNITS[key]]

        return pair

    def _scales_to_dict(
        self, scales: KolmogorovScales | TaylorScales | None, keys: list[str]
    ) -> dict[str, list | None] | None:
        """
        Turbulence scales as a dict of [value, unit] pairs.

        Args:
            scales: Kolmogorov or Taylor scales, or None.
            keys: Field names of the scales, in output order.

        Returns:
            {name: [value, unit]} for each key, or None if scales is None.
        """

        # no scales stay None; otherwise each field with its unit
        if scales is None:
            scales_dict = None
        else:
            scales_dict = {key: self._with_unit(key, getattr(scales, key)) for key in keys}

        return scales_dict

    @staticmethod
    def _value_from_unit_pair(
        data: dict[str, Any],
        key: str,
        *,
        required: bool,
    ) -> float | None:
        """
        Extract a numeric value from a canonical ``[value, unit]`` pair.

        Args:
            data: Serialized dictionary (FlowState.to_dict format).
            key: Field name to read.
            required: If true, the field may not be null.

        Returns:
            The value as a float, or None for a null optional field.

        Raises:
            KeyError: If the field is missing.
            TypeError: If the field is not a [value, unit] pair (or is null
                while required), or its value is not numeric.
            ValueError: If the unit is not the field's SI unit.
        """

        # read
        value_with_unit = data[key]

        # allow null only for optional FlowState fields
        if value_with_unit is None:
            if required:
                raise TypeError(f"{key} must be a [value, unit] pair, not null")
            value = None
        else:
            # validate the serialized pair structure
            if not isinstance(value_with_unit, list) or len(value_with_unit) != 2:
                raise TypeError(f"{key} must be a [value, unit] pair or null")

            raw_value, unit = value_with_unit
            expected_unit = _UNITS[key]
            if unit != expected_unit:
                raise ValueError(f"{key} must use unit {expected_unit!r}, got {unit!r}")
            if isinstance(raw_value, bool) or not isinstance(raw_value, (int, float)):
                raise TypeError(f"{key} value must be numeric")

            value = float(raw_value)

        return value

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> FlowState:
        """Build a FlowState from its canonical serialized dictionary.

        Args:
            data: Dictionary produced by :meth:`FlowState.to_dict`.

        Returns:
            Reconstructed flow state with numeric values in SI units.

        Raises:
            KeyError: If a required serialized field is missing.
            TypeError: If a field does not have the expected serialized type.
            ValueError: If a numeric field carries an unexpected unit.
        """

        # validate model definitions
        gas_model = data["gas_model"]
        if not isinstance(gas_model, str):
            raise TypeError("gas_model must be a string")

        transport_model_data = data["transport_model"]
        if transport_model_data is None:
            transport_model = None
        elif isinstance(transport_model_data, dict):
            transport_model = TransportSpec.from_dict(transport_model_data)
        else:
            raise TypeError("transport_model must be a dictionary or null")

        # reconstruct nested turbulence scales
        kolmogorov_data = data["kolmogorov"]
        if kolmogorov_data is None:
            kolmogorov = None
        elif isinstance(kolmogorov_data, dict):
            kolmogorov = KolmogorovScales(
                eta=cls._value_from_unit_pair(kolmogorov_data, "eta", required=True),
                tau=cls._value_from_unit_pair(kolmogorov_data, "tau", required=True),
                vel=cls._value_from_unit_pair(kolmogorov_data, "vel", required=True),
            )
        else:
            raise TypeError("kolmogorov must be a dictionary or null")

        taylor_data = data["taylor"]
        if taylor_data is None:
            taylor = None
        elif isinstance(taylor_data, dict):
            taylor = TaylorScales(
                lmbda=cls._value_from_unit_pair(taylor_data, "lmbda", required=True),
                re_lambda=cls._value_from_unit_pair(
                    taylor_data,
                    "re_lambda",
                    required=True,
                ),
            )
        else:
            raise TypeError("taylor must be a dictionary or null")

        # validate metadata fields that are not encoded as unit pairs
        atmosphere_model = data["atmosphere_model"]
        if atmosphere_model is not None and not isinstance(atmosphere_model, str):
            raise TypeError("atmosphere_model must be a string or null")

        notes = data["notes"]
        if notes is not None and not isinstance(notes, str):
            raise TypeError("notes must be a string or null")

        provenance = data["provenance"]
        if provenance is not None and not isinstance(provenance, dict):
            raise TypeError("provenance must be a dictionary or null")

        # build the complete state from canonical SI values
        state = cls(
            gas_model=gas_model,
            transport_model=transport_model,
            pres=cls._value_from_unit_pair(data, "pres", required=True),
            temp=cls._value_from_unit_pair(data, "temp", required=True),
            dens=cls._value_from_unit_pair(data, "dens", required=True),
            a=cls._value_from_unit_pair(data, "a", required=True),
            mach=cls._value_from_unit_pair(data, "mach", required=False),
            uvel=cls._value_from_unit_pair(data, "uvel", required=False),
            mu=cls._value_from_unit_pair(data, "mu", required=False),
            nu=cls._value_from_unit_pair(data, "nu", required=False),
            re1=cls._value_from_unit_pair(data, "re1", required=False),
            cp=cls._value_from_unit_pair(data, "cp", required=True),
            cv=cls._value_from_unit_pair(data, "cv", required=True),
            gamma=cls._value_from_unit_pair(data, "gamma", required=True),
            r_gas=cls._value_from_unit_pair(data, "r_gas", required=True),
            pr=cls._value_from_unit_pair(data, "pr", required=False),
            lref=cls._value_from_unit_pair(data, "lref", required=True),
            tref=cls._value_from_unit_pair(data, "tref", required=False),
            pres_stag=cls._value_from_unit_pair(data, "pres_stag", required=False),
            temp_stag=cls._value_from_unit_pair(data, "temp_stag", required=False),
            dens_stag=cls._value_from_unit_pair(data, "dens_stag", required=False),
            enth_stag=cls._value_from_unit_pair(data, "enth_stag", required=False),
            kolmogorov=kolmogorov,
            taylor=taylor,
            altitude=cls._value_from_unit_pair(data, "altitude", required=False),
            atmosphere_model=atmosphere_model,
            notes=notes,
            provenance=provenance,
        )

        return state

    def to_dict(self) -> dict[str, Any]:
        """
        Convert FlowState to a dictionary for JSON serialization.

        Each numeric value is output as [value, "unit"] for self-documentation
        and downstream tool safety. Nested NamedTuples (kolmogorov, taylor)
        are converted to dicts with the same format.

        Returns:
            The serialized state; FlowState.from_dict rebuilds it.
        """

        # the transport model as its spec dict, if there is one
        if self.transport_model is not None:
            transport_dict = self.transport_model.to_dict()
        else:
            transport_dict = None

        state_dict = {
            # model information
            "gas_model": self.gas_model,
            "transport_model": transport_dict,
            # static conditions
            "pres": self._with_unit("pres", self.pres),
            "temp": self._with_unit("temp", self.temp),
            "dens": self._with_unit("dens", self.dens),
            "a": self._with_unit("a", self.a),
            # flow kinematics
            "mach": self._with_unit("mach", self.mach),
            "uvel": self._with_unit("uvel", self.uvel),
            # transport
            "mu": self._with_unit("mu", self.mu),
            "nu": self._with_unit("nu", self.nu),
            "re1": self._with_unit("re1", self.re1),
            # gas properties
            "cp": self._with_unit("cp", self.cp),
            "cv": self._with_unit("cv", self.cv),
            "gamma": self._with_unit("gamma", self.gamma),
            "r_gas": self._with_unit("r_gas", self.r_gas),
            "pr": self._with_unit("pr", self.pr),
            # reference scales
            "lref": self._with_unit("lref", self.lref),
            "tref": self._with_unit("tref", self.tref),
            # stagnation conditions
            "pres_stag": self._with_unit("pres_stag", self.pres_stag),
            "temp_stag": self._with_unit("temp_stag", self.temp_stag),
            "dens_stag": self._with_unit("dens_stag", self.dens_stag),
            "enth_stag": self._with_unit("enth_stag", self.enth_stag),
            # turbulence scales
            "kolmogorov": self._scales_to_dict(self.kolmogorov, ["eta", "tau", "vel"]),
            "taylor": self._scales_to_dict(self.taylor, ["lmbda", "re_lambda"]),
            # atmosphere (if applicable)
            "altitude": self._with_unit("altitude", self.altitude),
            "atmosphere_model": self.atmosphere_model,
            # metadata (no units)
            "notes": self.notes,
            "provenance": self.provenance,
        }

        return state_dict

# Examples

Practical examples of using `flow_state` for common tasks.

## Python API

### Wind Tunnel Conditions

=== "BAM6QT"

    The Boeing/AFOSR Mach 6 Quiet Tunnel at Purdue:

    ```python
    from flow_state import solve
    from flow_state.io import summary

    # BAM6QT typical quiet conditions
    # p0 = 140 psi, T0 = 420 K
    state = solve(
        mach=6.0,
        pres_stag=(140.0, "psi"),
        temp_stag=420.0,
    )

    print(summary(state))
    ```

=== "AEDC Tunnel 9"

    Arnold Engineering Development Complex Tunnel 9 (White Oak):

    ```python
    from flow_state import solve
    from flow_state.io import summary

    # AEDC T9 high-enthalpy conditions
    # Mach 10, p0 = 1800 psi, T0 = 1000 K, nitrogen
    state = solve(
        mach=10.0,
        pres_stag=(1800.0, "psi"),
        temp_stag=1000.0,
        gas="n2",
    )

    print(summary(state))
    ```

=== "UA LT5"

    University of Alabama Ludwieg Tube 5:

    ```python
    from flow_state import solve
    from flow_state.io import summary

    # UA LT5 typical conditions
    # Mach 5, p0 = 100 psi, T0 = 375 K
    state = solve(
        mach=5.0,
        pres_stag=(100.0, "psi"),
        temp_stag=375.0,
    )

    print(summary(state))
    ```

### Flight Conditions

Altitudes are geometric, in meters above sea level; the default atmosphere is the US Standard Atmosphere 1976. A velocity can replace the Mach number: `solve(uvel=1800.0, altitude=30_000)`.

=== "STORT (USSA76)"

    Sounding Rocket Transition (STORT) trajectory point using US Standard Atmosphere:

    ```python
    from flow_state import solve
    from flow_state.io import summary

    # STORT trajectory point
    # Mach 6, altitude 30 km
    state = solve(
        mach=6.0,
        altitude=30_000,
        atm="ussa76",
    )

    print(summary(state))
    ```

=== "STORT (CIRA86)"

    Same STORT trajectory point using CIRA-86 with latitude/month:

    ```python
    from atmosphere_models import CIRA86

    from flow_state import solve
    from flow_state.io import summary

    # STORT trajectory point with CIRA-86
    # Mach 6, altitude 30 km, mid-latitude summer
    cira = CIRA86(latitude=35, month=7)
    state = solve(
        mach=6.0,
        altitude=30_000,
        atm=cira,
    )

    print(summary(state))
    ```

=== "HIFiRE-1"

    Hypersonic International Flight Research Experimentation (HIFiRE-1):

    ```python
    from flow_state import solve
    from flow_state.io import summary

    # HIFiRE-1 trajectory point
    # Mach 7, altitude 25 km
    state = solve(
        mach=7.0,
        altitude=25_000,
    )

    print(summary(state))
    ```

## CLI

### Direct Options

=== "BAM6QT"

    ```bash
    flow-state run --mach 6 --pres-stag 140 --pres-stag-unit psi --temp-stag 420
    ```

=== "AEDC Tunnel 9"

    ```bash
    flow-state run --mach 10 --pres-stag 1800 --pres-stag-unit psi --temp-stag 1000 --gas n2
    ```

=== "HIFiRE-1"

    ```bash
    flow-state run --mach 7 --altitude 25000
    ```

### Config Files

=== "BAM6QT"

    ```toml title="bam6qt.toml"
    # mach number [-]
    mach = 6.0
    # stagnation pressure
    pres_stag = [140, "psi"]
    # stagnation temperature [K]
    temp_stag = 420
    ```

    [:material-download: Download](configs/bam6qt.toml){ .md-button .md-button--primary download="bam6qt.toml" }

=== "AEDC Tunnel 9"

    ```toml title="aedc_t9.toml"
    # mach number [-]
    mach = 10.0
    # stagnation pressure
    pres_stag = [1800, "psi"]
    # stagnation temperature [K]
    temp_stag = 1000
    # gas: nitrogen (perfect gas, Sutherland viscosity for nitrogen)
    gas = "n2"
    ```

    [:material-download: Download](configs/aedc_t9.toml){ .md-button .md-button--primary download="aedc_t9.toml" }

=== "HIFiRE-1"

    ```toml title="hifire1.toml"
    # mach number [-]
    mach = 7.0
    # geometric altitude above sea level [m] (US Standard Atmosphere 1976)
    altitude = 25000
    ```

    [:material-download: Download](configs/hifire1.toml){ .md-button .md-button--primary download="hifire1.toml" }

=== "STORT (CIRA86)"

    ```toml title="stort_cira.toml"
    # mach number [-]
    mach = 6.0
    # geometric altitude above sea level [m]
    altitude = 30000

    [atmosphere]
    # model name (ussa76, cira86)
    model = "cira86"
    # latitude [deg], -80 to 80 (north positive)
    latitude = 35
    # month of the year, 1 to 12
    month = 7
    ```

    [:material-download: Download](configs/stort_cira.toml){ .md-button .md-button--primary download="stort_cira.toml" }

Run with:

```bash
flow-state run --config <filename>.toml
```

See [CLI Usage](user-guide/cli.md) and [Config Files](user-guide/config-files.md) for more details.


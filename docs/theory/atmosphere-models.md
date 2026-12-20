# Atmosphere Models

`flow_state` includes standard atmosphere models to compute pressure, temperature, and density at a given altitude.

For usage examples, see [Examples](../examples.md#flight-conditions) and [Config Files](../user-guide/config-files.md).

## Overview

| Model | Function/Class | Altitude Range | Lat/Season | Reference |
|-------|----------------|----------------|------------|----------|
| [USSA76](#ussa76) | `USSA76()` | −5 to 1000 km | No | [^noaa_1976] |
| [CIRA86](#cira86) | `CIRA86()` | 0–120 km | Yes | [^cira1986] |

Both models take the **geometric altitude** \(z\) in meters (height above sea level), as a single value or a numpy array, and return an `AtmosphereState` with the kinetic temperature, pressure and density (floats for a single altitude, arrays of the same shape otherwise). An altitude outside the model's range raises a `ValueError` naming the range.

## Geometric and Geopotential Altitude {#geopotential}

The US Standard Atmosphere defines its layers below 86 km in **geopotential altitude** \(H\) (geopotential meters, m′): the height through which a unit mass is lifted in a uniform gravity \(g_0\) to gain the same potential energy [^noaa_1976] (eqs 15–16, p. 8). With gravity falling off as

\[
g(z) = g_0 \left( \frac{r_0}{r_0 + z} \right)^2 \qquad \text{(eq 17, p. 8)}
\]

the two altitudes are related by

\[
H = \frac{r_0 \, z}{r_0 + z}, \qquad z = \frac{r_0 \, H}{r_0 - H} \qquad \text{(eqs 18–19, p. 8)}
\]

with \(r_0 = 6356.766\) km (p. 4) and \(g_0 = 9.80665\) m/s² (p. 2). \(H\) is smaller than \(z\): by 0.8 km at \(z = 71\) km and 1.1 km at 86 km. `geometric_to_geopotential(z)` and `geopotential_to_geometric(H)` implement eqs (18) and (19); a caller with a geopotential altitude evaluates the model at `geopotential_to_geometric(H)`.

## US Standard Atmosphere 1976 (USSA76) {#ussa76}

The default model [^noaa_1976]. Defines a single reference atmosphere independent of latitude and season.

- Valid from −5 to 1000 km (geometric altitude)
- Below 86 km: piecewise linear molecular-scale temperature in geopotential altitude, hydrostatic equilibrium and ideal gas
- From 86 to 1000 km: kinetic temperature from the report's closed-form profile, pressure and density interpolated in the report's Table I

Constants, all from the report (page numbers are its printed pages): \(g_0 = 9.80665\) m/s² (p. 2), \(r_0 = 6356.766\) km (p. 4), \(R^* = 8.31432 \times 10^3\) J/(kmol·K) (p. 2), \(\mathcal{M}_0 = 28.9644\) kg/kmol (p. 9), \(P_0 = 101325\) Pa and \(T_0 = 288.15\) K (p. 2). The gas constant of air is \(R^*/\mathcal{M}_0 = 287.0531\) J/(kg·K); the gas models use the same value (`PerfectGas.air()`, and the cold-air limit of `ParkAir` and `EquilibriumAir`), from `flow_state.constants`.

### Layer Structure (−5 to 86 km)

Table 4 of the report (p. 3) defines the molecular-scale temperature \(T_M\) by its gradient \(L_{M,b}\) in each layer:

| Layer | Base Altitude \(H_b\) | Base Temp \(T_{M,b}\) | Lapse Rate \(L_{M,b}\) |
|-------|---------------|-----------|------------|
| Troposphere | 0 km′ | 288.15 K | −6.5 K/km′ |
| Tropopause | 11 km′ | 216.65 K | 0 K/km′ |
| Stratosphere 1 | 20 km′ | 216.65 K | +1.0 K/km′ |
| Stratosphere 2 | 32 km′ | 228.65 K | +2.8 K/km′ |
| Stratopause | 47 km′ | 270.65 K | 0 K/km′ |
| Mesosphere 1 | 51 km′ | 270.65 K | −2.8 K/km′ |
| Mesosphere 2 | 71 km′ | 214.65 K | −2.0 K/km′ |

The last layer ends at \(H_7 = 84.852\) km′, which is \(z = 86\) km. The troposphere's equations also hold down to \(H = -5\) km′ (p. 12).

### Equations

The geometric altitude is converted to \(H\) with eq (18). Then

\[
T_M = T_{M,b} + L_{M,b} (H - H_b) \qquad \text{(eq 23, p. 10)}
\]

and for gradient layers (\(L_{M,b} \neq 0\)) and isothermal layers (\(L_{M,b} = 0\)), eqs (33a) and (33b) (p. 12):

\[
P = P_b \left( \frac{T_{M,b}}{T_M} \right)^{g_0 \mathcal{M}_0 / (R^* L_{M,b})}, \qquad
P = P_b \exp\left( -\frac{g_0 \mathcal{M}_0 (H - H_b)}{R^* T_{M,b}} \right)
\]

Density follows from the ideal gas law, eq (42) (p. 15):

\[
\rho = \frac{P \, \mathcal{M}_0}{R^* \, T_M}
\]

The kinetic temperature is \(T = T_M \cdot \mathcal{M}/\mathcal{M}_0\), with \(\mathcal{M}\) the mean molecular weight of air. Below 80 km \(\mathcal{M} = \mathcal{M}_0\), so \(T = T_M\). Between 80 and 86 km \(\mathcal{M}/\mathcal{M}_0\) falls from 1 to 0.999579 (table 8, p. 9; interpolated linearly in \(z\)), so \(T\) meets \(T_7 = 186.8673\) K at 86 km (eq 25, p. 10) without a step. The report's own Table I lists \(T_M\) in its temperature column below 86 km (p. 9).

### 86 to 1000 km

Above 86 km the report defines the kinetic temperature in geometric altitude by four functions with a continuous gradient (table 5, p. 4; eqs 24–32, pp. 10–11):

| Range | Form | \(T(z)\) |
|-------|------|----------|
| 86–91 km | isothermal | \(T_7 = 186.8673\) K |
| 91–110 km | ellipse | \(T_c + A \sqrt{1 - ((z - z_8)/a)^2}\), \(T_c = 263.1905\) K, \(A = -76.3232\) K, \(a = -19.9429\) km |
| 110–120 km | linear | \(240.0 \text{ K} + 12.0 \text{ K/km} \, (z - 110 \text{ km})\) |
| 120–1000 km | exponential | \(T_\infty - (T_\infty - T_{10}) \exp(-\lambda \xi)\), \(T_\infty = 1000\) K, \(T_{10} = 360\) K, \(\lambda = 0.01875\) km⁻¹, \(\xi = (z - z_{10})(r_0 + z_{10})/(r_0 + z)\) |

Pressure and density above 86 km come from the number densities of the individual gas species (eqs 33c, 35), which the model does not recompute. Instead they are interpolated linearly in \(\ln P\) and \(\ln \rho\) between the rows of Table I (geometric altitude, metric units, pp. 68–73: every 0.5 km to 100 km, 1 km to 300 km, 2 km to 500 km, 5 km to 1000 km), stored with their page numbers in `flow_state/atmosphere/data/ussa76_86_1000km.csv`. Leaving out every other row, the interpolation misses the omitted rows by at most 0.33 % (pressure) and 0.45 % (density), near 110 km; at the table's own spacing the error is about a quarter of that.

### Flow States from an Altitude

`solve(altitude=..., mach=...)` (or `uvel=...`) takes the pressure and temperature from the atmosphere model and computes density, speed of sound and the other properties with the gas model; for air that is a perfect gas with the same \(R^*/\mathcal{M}_0\), so below 80 km the flow state's density equals the atmosphere's. Above about 80 km the perfect-gas flow state keeps \(\mathcal{M}_0\) while the atmosphere's mean molecular weight falls, so their densities differ there (by 0.04 % at 86 km and 2 % at 100 km).

## COSPAR International Reference Atmosphere (CIRA86) {#cira86}

Latitude and season-dependent model [^cira1986].

!!! warning "Temperature table of unverified origin"
    The temperature table in `cira86.py` is an approximation of unverified origin: its values are rounded to 5 K and have not been checked against the published CIRA-86 tables. It will be replaced by those tables.

What the model covers:

- Altitude: 0 to 120 km, geometric
- Temperature: tabulated every 10 km, linear in altitude between the table points
- Latitude: −90° to 90° accepted; the table covers −80° to 80° in 20° steps, interpolated linearly between them, and the ±80° profile is used poleward of ±80°
- Hemispheres: separate Northern and Southern Hemisphere profiles (no mirroring)
- Months: January and July profiles; other months are interpolated linearly in the month number (weight \((m - 1)/6\) towards July for February to June, \((13 - m)/6\) for August to December), so the weight changes by 1/6 from each month to the next, December to January included

Pressure follows from hydrostatic equilibrium of the temperature profile, starting from 101325 Pa at sea level for every latitude and month:

\[
\frac{d \ln p}{dz} = -\frac{g(z)}{R \, T(z)}
\]

with gravity decreasing with altitude by eq (17) of the US Standard Atmosphere (above) and \(R = R^*/\mathcal{M}_0 = 287.0531\) J/(kg·K). The integral is evaluated by Gauss–Legendre quadrature over each 10 km table segment and is converged to round-off. Density follows from the ideal gas law with the same \(R\). The drop of the mean molecular weight above about 90 km is not modeled.

Parameters:

| Parameter | Range | Description |
|-----------|-------|-------------|
| `latitude` | −90° to 90° | Degrees North (negative: South); table rows every 20° from −80° to 80° |
| `month` | 1–12 | Month of year (January = 1) |

## When to Use Which

**USSA76** is sufficient for:

- Most CFD applications in the lower atmosphere (< 50 km)
- General-purpose calculations, and trajectories up to 1000 km
- When latitude/season effects are negligible

**CIRA86** is preferred when:

- Latitude effects matter (polar vs. equatorial trajectories)
- Seasonal variations are important

Until its temperature table is replaced by the published CIRA-86 tables, treat CIRA86 results as indicating trends with latitude and season rather than reference values.

## References

[^noaa_1976]: NOAA, NASA & USAF (1976). *U.S. Standard Atmosphere, 1976*. NOAA-S/T 76-1562, U.S. Government Printing Office.
	[View report](https://www.ngdc.noaa.gov/stp/space-weather/online-publications/miscellaneous/us-standard-atmosphere-1976/us-standard-atmosphere_st76-1562_noaa.pdf).

[^cira1986]: Rees, D., Barnett, J. J., and Labitzke, K. *COSPAR International
	Reference Atmosphere: 1986. Part II: Middle Atmosphere Models*. Advances in
	Space Research 10(12), 1990.
	[doi:10.1016/0273-1177(90)90386-E](https://doi.org/10.1016/0273-1177(90)90386-E).

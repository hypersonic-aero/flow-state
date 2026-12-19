# Transport Models

Viscosity models available in `flow_state`. All models compute [dynamic viscosity](https://www.grc.nasa.gov/www/k-12/airplane/viscosity.html) \(\mu\) as a function of temperature, as well as the temperature derivative \(d\mu/dT\).

## Overview

| Model | Class | Gases | Reference |
|-------|-------|-------|-----------|
| [Sutherland's Law](#sutherland) | `Sutherland` | Air, N2, Custom | [^sutherland1893] |
| [Sutherland's Law with LTC](#sutherland_ltc) | `SutherlandLowTemp` | Air | [^mack1969] |
| [Sutherland's Law with LTC (Blended)](#sutherland_blended) | `SutherlandBlended` | Air | - |
| [Keyes](#keyes) | `Keyes` | Air, N2 | [^keyes1951] |
| [Power Law](#power-law) | `PowerLaw` | Air | [^white2006] |

## Sutherland's Law {#sutherland}

The standard Sutherland formula [^sutherland1893]:

\[
\mu(T) = \mu_{\text{ref}} \left( \frac{T}{T_{\text{ref}}} \right)^{3/2} \frac{T_{\text{ref}} + S}{T + S}
\]

The temperature derivative is:

\[
\frac{d\mu}{dT} = \frac{\mu_{\text{ref}} (T_{\text{ref}} + S)}{T_{\text{ref}}^{3/2}} \cdot \frac{\sqrt{T} \left( \frac{1}{2} T + \frac{3}{2} S \right)}{(T + S)^2}
\]

Valid for moderate temperatures (~100 K to ~1900 K for air).

| Gas | \(\mu_{\text{ref}} \, [Pa \cdot s]\) | \(T_{\text{ref}} \, [K]\) | \(S \, [K]\) |
|-----|----------------------------|------------------------|-----------|
| Air | \(1.716 \times 10^{-5}\) | 273.15 | 110.4 |
| Nitrogen | \(1.663 \times 10^{-5}\) | 273.15 | 106.7 |

## Sutherland's Law with Low-Temperature Correction (LTC) {#sutherland_ltc}

Prevents unphysical viscosity at very low temperatures where Sutherland's law breaks down [^mack1969]:

\[
\mu(T) = \begin{cases}
c_2 T_1 & T < T_1 \\
c_2 T & T_1 \leq T \leq T_2 \\
\dfrac{c_1 T^{3/2}}{T + S} & T > T_2
\end{cases}
\]

where (defaults, all can be set as parameters `c1`, `c2`, `S`, `T1`, `T2`):

- \(c_1 = 1.458 \times 10^{-6}\) kg/(m·s·K\(^{1/2}\))
- \(S = 110.4\) K
- \(T_1 = 40\) K
- \(T_2 = 110.4\) K
- \(c_2 = c_1 \sqrt{T_2} / (T_2 + S) = 6.9381389247 \times 10^{-8}\) kg/(m·s·K)

The default \(c_2\) is the slope of the line through the origin that meets Sutherland's law at \(T_2\), so \(\mu\) is continuous at \(T_2\). It is computed from \(c_1\), \(S\) and \(T_2\) when `c2` is not given, so it stays continuous when those are changed. An explicit `c2` is used as given, even if it breaks continuity at \(T_2\). At \(T_1\), \(\mu\) is continuous for any \(c_2\).

The temperature derivative is:

\[
\frac{d\mu}{dT} = \begin{cases}
0 & T < T_1 \\
c_2 & T_1 \leq T \leq T_2 \\
\dfrac{c_1 \sqrt{T} \left( \frac{1}{2} T + \frac{3}{2} S \right)}{(T + S)^2} & T > T_2
\end{cases}
\]

Since \(\mu / T\) of Sutherland's law is largest at \(T = S\), the line with the default \(c_2\) is tangent to Sutherland's curve when \(T_2 = S\) (the default). Then \(d\mu/dT\) is continuous at \(T_2\) as well; for \(T_2 \neq S\) it has a kink there. At \(T_1\), \(d\mu/dT\) steps from 0 to \(c_2\). The linear branch includes both switch temperatures, so at exactly \(T_1\) and \(T_2\) the derivative returned is \(c_2\).

## Sutherland's Law with Low-Temperature Correction Blended (LTC-blended) {#sutherland_blended}

Smoother transition using a degree-7 polynomial blend in \(T/S\). This avoids discontinuities in the derivative that can cause numerical issues:

\[
\mu(T) = \begin{cases}
c_2 T & T \leq T_1 \\
a_0 \sum_{i=1}^{8} a_i \frac{T^{8-i}}{S^{8-i}} & T_1 < T \leq T_2 \\
\dfrac{c_1 T^{3/2}}{T + S} & T > T_2
\end{cases}
\]

where (defaults; `c1`, `c2` and `S` can be set as parameters):

- \(c_1 = 1.458 \times 10^{-6}\) kg/(m·s·K\(^{1/2}\))
- \(S = 110.4\) K
- \(c_2 = c_1 \sqrt{S} / (2 S) = 6.9381389247 \times 10^{-8}\) kg/(m·s·K)
- \(T_1 = 100\) K
- \(T_2 = 130\) K

The default \(c_2\) is the slope of the line through the origin that is tangent to Sutherland's curve at \(T = S\) (the same value as the default of the [LTC model](#sutherland_ltc)). The blend polynomial matches \(\mu\) and its first three derivatives of that line at \(T_1\) and of Sutherland's law at \(T_2\), so with the default \(c_2\), \(\mu\) and \(d\mu/dT\) are continuous at both switch temperatures up to the rounding of the stored coefficients (about \(10^{-7}\) relative). The coefficients are fixed numbers for the default \(c_1\) and \(S\): other values break continuity at \(T_1\) and \(T_2\), and an explicit `c2` (used as given) breaks it at \(T_1\).

Polynomial coefficients:

| \(i\) | \(a_i\) |
|-------|--------|
| 0 | \(7.659704848 \times 10^{-6}\) kg/(m·s) |
| 1 | \(-44.79148053679334\) |
| 2 | \(319.5188079744342\) |
| 3 | \(-971.6235566382709\) |
| 4 | \(1632.645086771892\) |
| 5 | \(-1637.375578884298\) |
| 6 | \(980.2775658900685\) |
| 7 | \(-323.4667180557399\) |
| 8 | \(45.8157988617632\) |

The temperature derivative in the polynomial region (\(T_1 < T \leq T_2\)) is:

\[
\frac{d\mu}{dT} = \frac{a_0}{S} \sum_{i=1}^{7} (8-i) \, a_i \left( \frac{T}{S} \right)^{7-i}
\]

## Keyes Model {#keyes}

High-temperature viscosity law [^keyes1951] [^priebe2012] [^roy2006]:

\[
\mu(T) = \frac{a_0 \sqrt{T}}{1 + a_1 \cdot 10^{-a_2/T} / T}
\]

Often used for hypersonic flows where temperatures can be very high.

| Gas | \(a_0 [kg/(m \cdot s \cdot \sqrt{K})]\) | \(a_1 [K]\) | \(a_2 [-]\) |
|-----|-------------------------|-------------|-------------|
| Air | \(1.488 \times 10^{-6}\) | 122.1 | 5.0 |
| Nitrogen | \(1.418 \times 10^{-6}\) | 116.4 | 5.0 |

The temperature derivative is:

\[
\frac{d\mu}{dT} = a_0 \left( \frac{1}{2\sqrt{T} \cdot D} - \frac{\sqrt{T} \cdot D'}{D^2} \right)
\]

where \(D = 1 + a_1 \cdot 10^{-a_2/T} / T\) and \(D' = a_1 \cdot 10^{-a_2/T} (a_2 \ln 10 - T) / T^3\).

## Power Law {#power-law}

Simple power-law model [^white2006]:

\[
\mu(T) = \mu_{\text{ref}} \left( \frac{T}{T_{\text{ref}}} \right)^m
\]

The temperature derivative is:

\[
\frac{d\mu}{dT} = \frac{m \, \mu_{\text{ref}}}{T_{\text{ref}}} \left( \frac{T}{T_{\text{ref}}} \right)^{m-1}
\]

Useful for simplified analyses or specific temperature ranges. Typical exponent \(m\) ranges from 0.5 to 1.0.

## References

[^sutherland1893]: Sutherland, William. "The viscosity of gases and molecular
	force." *The London, Edinburgh, and Dublin Philosophical Magazine and
	Journal of Science* 36(223), 507-531, 1893.
	[doi:10.1080/14786449308620508](https://doi.org/10.1080/14786449308620508).

[^mack1969]: Mack, Leslie M. *Boundary-Layer Stability Theory*. Jet Propulsion
	Laboratory, Document ID 19900029782, 1969.
	[View report](https://ntrs.nasa.gov/citations/19900029782).

[^keyes1951]: Keyes, Frederick G. "A Summary of Viscosity and Heat Conduction
	Data for He, A, H2, O2, N2, CO, CO2, H2O and Air." *Transactions of the
	American Society of Mechanical Engineers* 73, 589-596, 1951.
	[doi:10.1115/1.4016335](https://doi.org/10.1115/1.4016335).

[^priebe2012]: Priebe, Stephan and Martin, M. Pino. "Low-frequency unsteadiness
	in shock wave-turbulent boundary layer interaction." *Journal of Fluid
	Mechanics* 699, 1-49, 2012.
	[doi:10.1017/jfm.2011.560](https://doi.org/10.1017/jfm.2011.560).

[^roy2006]: Roy, Christopher J. and Blottner, Frederick G. "Review and
	assessment of turbulence models for hypersonic flows." *Progress in
	Aerospace Sciences* 42(7-8), 469-530, 2006.
	[doi:10.1016/j.paerosci.2006.12.002](https://doi.org/10.1016/j.paerosci.2006.12.002).

[^white2006]: White, Frank M. *Viscous Fluid Flow*. 3rd ed., McGraw-Hill, 2006.

# Gas Properties

The thermodynamic state of a gas is characterized by:

| Property | Symbol | Units | Description |
|----------|--------|-------|-------------|
| Specific gas constant | \(R\) | J/(kg·K) | \(R = R^* / \mathcal{M}\) with the universal gas constant \(R^*\) and the molar mass \(\mathcal{M}\) |
| Specific heat ratio | \(\gamma\) | - | \(\gamma = c_p / c_v\) |
| Specific heat (const. pressure) | \(c_p\) | J/(kg·K) | Energy to raise temperature at constant pressure |
| Specific heat (const. volume) | \(c_v\) | J/(kg·K) | Energy to raise temperature at constant volume |

These are related by:

\[
R = c_p - c_v, \qquad \gamma = \frac{c_p}{c_v}, \qquad c_p = \frac{\gamma R}{\gamma - 1}, \qquad c_v = \frac{R}{\gamma - 1}
\]

For a **perfect gas**, these properties are constant. For **real gases** at high temperatures, they become temperature-dependent (see [Gas Models](gas-models.md)).

## Standard Values

| Gas | \(R\) [J/(kg·K)] | \(\gamma\) | \(c_p\) [J/(kg·K)] | \(c_v\) [J/(kg·K)] |
|-----|------------------|------------|--------------------|--------------------|
| Air | 287.0531 | 1.4 | 1004.69 | 717.63 |
| N₂  | 296.8  | 1.4 | 1038.8 | 742.0 |

The gas constant of air is that of the US Standard Atmosphere 1976 [^noaa_1976]: \(R^*/\mathcal{M}_0\) with \(R^* = 8.31432 \times 10^3\) J/(kmol·K) (p. 2) and \(\mathcal{M}_0 = 28.9644\) kg/kmol (p. 9). The gas models and the atmosphere models share it (`flow_state.constants.R_AIR`), so a flight state's density equals the atmosphere's below 80 km (see [Atmosphere Models](atmosphere-models.md#ussa76)).

[^noaa_1976]: NOAA, NASA & USAF (1976). *U.S. Standard Atmosphere, 1976*. NOAA-S/T 76-1562, U.S. Government Printing Office.


# Atmosphere Comparison

!!! warning "Under Construction"
    This page is incomplete.

The figures compare the US Standard Atmosphere 1976 (USSA76) with CIRA86 at the equator and at 40° north and south, in January and July, from 0 to 86 km geometric altitude. The CIRA86 temperature table is an approximation of unverified origin (see [Atmosphere Models](atmosphere-models.md#cira86)), so the differences below show trends with latitude and season, not reference values.

## Temperature

![Temperature comparison](../assets/atmosphere_temp_comparison.png)

Both models have the same overall structure: troposphere, tropopause near 11 to 20 km, warm stratopause near 50 km and a cold mesosphere above. CIRA86 differs from USSA76 by up to about 22 K (bottom row: CIRA86 minus USSA76, in kelvin). At the equator the January and July profiles coincide and are warmer than USSA76 near the ground (300 K against 288.15 K). At 40° the seasons separate above 60 km: the winter mesosphere is up to about 22 K colder and the summer mesosphere up to about 19 K warmer than USSA76; the sign follows the season, so it flips between the hemispheres.

## Density

![Atmosphere model comparison for density](../assets/atmosphere_dens_comparison.png)

On a logarithmic scale the density profiles lie on top of each other, but the relative differences (bottom row) are not small. Density follows from the hydrostatic pressure, which integrates the temperature from sea level, so temperature differences accumulate with altitude:

- at 40°, CIRA86 is within about 10 % of USSA76 below 40 km;
- at the equator, CIRA86 is denser than USSA76 above about 20 km: up to 16 % below 40 km and 19 % between 40 and 80 km;
- at 40°, the seasons diverge above 60 km, to between −30 % and +32 % at 86 km.

For the dynamic pressure or the unit Reynolds number of a flight condition, the choice of model therefore matters at the 10 % level from about 20 km up.

![CIRA86 latitude grid](../assets/cira86_latitude_grid.png)

## Reproducing These Plots

The scripts write the figures to `docs/assets`:

```bash
python scripts/temp_graph_atmosphere_models.py     # T
python scripts/atmosphere_density_plotter.py       # rho
python scripts/generate_latitude_grid.py           # CIRA86 latitude schematic
```

## Sample Trajectory Calculation

The unit Reynolds number along two flight trajectories, \(\rho u / \mu\) with Sutherland viscosity and \(L = 1\) m, from the atmosphere's density and temperature at each point.

### HIFiRE-1

HIFiRE-1 flight experiment, 2007 (Kimmel). The trajectory reaches about 276 km; the figure shows only the points up to 86 km, the ascent and the descent, where the Reynolds number is between about \(10^3\) and \(5 \times 10^7\).

![Sample Trajectory 1](../assets/re1_hifire1.png)

At the equator CIRA86 gives up to about 19 % more than USSA76 in the middle of each leg. At 40° the difference changes sign with the season and grows towards the top of the plotted range, to about ±25 % near 86 km, following the density differences above.

### STORT

STORT flight experiment (up to about 38 km).

![Sample Trajectory 2](../assets/re1_stort.png)

The profiles follow the same trend. At the equator CIRA86 is up to 14 % above USSA76 at the highest part of the trajectory; at 40° the difference stays within about ±13 % and changes sign with the season.

The figures were generated with the scripts below, which read the digitized trajectories (`trajectory_digitized_hifire_1_no_confidence_band.dat`, `trajectory_digitized_stort_no_confidence_band.dat`; not part of the repository) from the current folder:

```bash
python scripts/test_trajectory_1_calculation.py
python scripts/stort_trajectory_reynolds_number_comparison.py
```

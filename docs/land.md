# Land

Where districts get their names, and where the land between the streets is divided into parcels.
This is the studio: `dotnet watch --project web`, then **Studio** at the top. It writes to the project's own
files, so it only exists in development and only answers this computer.

The [map](map.md) shows the real ground from straight above, north up.

| Word | Means |
|---|---|
| District | a part of the city with a name, and a note on how it should feel |
| Plot | land with streets, water, railway or open green all around it |
| Parcel | a piece of a plot for one building, with its front on a street |

Parcels are empty: what stands there today is ignored. Only landmarks keep a parcel of their own.

On the map, plots have a blue overlay. The boxes under the small map turn districts, plots and parcels on and off.

## Using it

1. **New district.** Start from one of the 35 suburb boundaries on the map, or draw a line round it. It
   can be rough: a plot belongs to the district if most of it is inside. Where districts
   overlap, the smaller one has the plot.
2. **Divide into parcels.** Give a width along the street and a depth. **Another way** divides it again with
   the same sizes, **Clear parcels** takes them away.
3. **Tap a plot** to give it parcels of its own size, or to keep it open.

Large plots keep undivided land in the middle, because a parcel needs a street.

The container terminals are kept open, each as one big plot: `1458w-2278n` (Colombo International,
South Asia Gateway and East, which touch), `227w-2010n` (Jaya) and `34e-3325n` (Unity).

## Files

| File | What it is |
|---|---|
| `data/districts.json` | what was decided: districts, parcel sizes and the plots that differ. Commit this |
| `data/suburbs.json` | the suburbs: our name, the real one, their district, where the name goes and what they are known for. Edit by hand, then run `generate-map.py` and `generate-land.py` and restart the app |
| `web/Data/land.json` | the plots and parcels that follow from it, in metres from the map origin; not in git |
| `scripts/land.py` | the rules |
| `scripts/generate-land.py` | makes `land.json`. The studio runs it with `--parcels` after every change |

- It needs `python3` with shapely. Set `Studio:Python` in the settings if that is somewhere else.
- The same settings always give the same parcels.
- A plot is named after where it is: `334w-702n` is 334 m west and 702 m north of the map origin.
- The first side of a parcel is its front.
- The 3D city puts its buildings on these parcels. A plot without any gets its own ([density.md](density.md)).

## Rules

- **Streets divide land; driveways and footpaths do not.** Motorways and elevated roads still being
  built are left out, as in the 3D city.
- **Parks, pitches, woods, wetland and beaches stay open** and are not plots. Neither are traffic islands.
- **The longest street front is divided first** and gets the corners.
- **Two rows of parcels meet in the middle** when there is a street on both sides and little room between them.
- **Scraps** too small for a building are joined to the parcel beside them.

`python3 scripts/test_land.py` checks the rules on the whole map.

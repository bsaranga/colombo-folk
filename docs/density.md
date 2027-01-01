# Density

Where the first buildings of the city go. In the studio ([land.md](land.md)), choose **Density** at the top.

A **hotspot** is a place the first buildings gather around, such as Galle Face Hotel. It has:

| | Means |
|---|---|
| Peak density | the chance that a parcel in the middle starts with a building |
| Spread | how wide it is: the standard deviation of a circular normal (Gaussian) distribution, in metres |

At a distance `d` from the middle the chance is `peak · exp(−d² / (2 · spread²))`: 61% of the peak is left at one
spread, 14% at two, 1% at three.

Where hotspots overlap, each gets its own try: `1 − (1 − a) · (1 − b)`. Together they make a building more
likely, but never more than certain.

## Using it

1. **New hotspot.** Start at a landmark, or tap the map. Tap again to put it somewhere else.
2. **Drag the middle** to move it, and the knob on the dashed ring to change the spread. The ring is one spread out.
3. **Save.** To change it later, tap its name on the map or in the list.

The redder the map, the higher the chance. The **Density** box under the small map also shows it while you work on the land.

Buildings go on parcels, so the list only says how many to expect once a district has been divided.

## Files

| File | What it is |
|---|---|
| `data/hotspots.json` | the hotspots: `at` is latitude and longitude, `peak` is from 0 to 1. Made when the first one is saved. Commit this |
| `web/Studio/Hotspots.cs` | the distribution, and how hotspots add up |

Nothing uses the hotspots yet: the 3D city still stands on today's footprints.

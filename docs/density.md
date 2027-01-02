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

The list says how many parcels to expect a building on, once a district has been divided.

## From hotspots to buildings

`python3 scripts/generate-city.py` builds the 3D city again, in about two minutes. Restart the app afterwards.
For every plot, `scripts/seeds.py`:

1. **Picks one kind of block**, such as shops, villas or works. Each district has its own mix, and some kinds
   like the water, the railway, a main street or the middle of a hotspot.
2. **Takes its parcels.** Those of the studio if the plot is divided there, else parcels of a size that suits the kind.
3. **Rolls a die for each parcel** against the chance at its middle.
4. **Puts a building on it** that fits, with its front on the street. On a corner it gets two fronts. Villas stand back
   in a garden, and a row of shops shares its walls.

- Plots that are kept open stay empty. So does the ground of landmarks, station roofs and the models below.
- The dice depend only on the parcel. The same settings give the same city, and making a hotspot stronger adds
  buildings without changing those that were there.
- Streets, grass and trees follow: a stronger hotspot turns dirt tracks into cobbled streets ([terrain.md](terrain.md)).
- The mix is in `data/blocks.json`. Change a weight there to get, say, more villas in Cinnamon Enclave.

## A model on several plots

`data/placed.json` puts a building of ours, such as the [Harbour Office](../3d-experiments/blender/README.md#for-the-game), on any number of plots:

```json
{ "harbour-office": ["1129w-1180n", "180w-1616n"] }
```

- **The plot's name** is the one the studio shows when you tap it. It may not be one that is kept open.
- **The spot is found for you:** with its front along a street, looking at the water, the nearer the better.
- **The ground is made level** there, and houses and trees keep off it. The rest of the plot is built on as before.
- If it does not fit, `generate-city.py` stops and says so.

## Files

| File | What it is |
|---|---|
| `data/hotspots.json` | the hotspots: `at` is latitude and longitude, `peak` is from 0 to 1. Made when the first one is saved. Commit this |
| `data/placed.json` | which plots get a model of ours |
| `data/blocks.json` | the kinds of blocks: which districts have them, their parcel size and their buildings |
| `web/Studio/Hotspots.cs` | the distribution, and how hotspots add up |
| `scripts/seeds.py` | the steps above. `scripts/test_city.py` checks them on the whole map |

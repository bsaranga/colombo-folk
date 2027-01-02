# The world

When and where the game is set, and how each part of the city should feel. Decided by the
project owner on 1 January 2027.

## Period

**Mid 1800s**, British Colombo with its Dutch past still standing.

The real city of that time, as a guide for anything we add:

| Thing | In Colombo |
|---|---|
| Railway | First train in 1864, so only at the very end of the period |
| Gas street lamps | From 1872, so lamps before that burn oil |
| Rickshaws | From the 1880s or 1890s: too late |
| Trams | From about 1900: too late |
| Walls of the Fort | Stood until about 1870 |

Carts, carriages and people on foot fill the streets.

## Districts

| District | In short |
|---|---|
| Port District | Seamen, shipbuilders, tradesmen and merchants. Never quite sleeps |
| Cinnamon Enclave | Aristocrats, officials and old money. Calm outside, rivalry behind the gates |
| The Old Bazaar | Crowded market streets, where wealth shows as influence and reputation |
| The Foundry Ward | Smoke, machinery and railway sidings. The workers and owners who build the modern city |

The full descriptions are in `data/districts.json`, written by the project owner.

Each district has suburbs with names of our own, and something each is known for: 39 in all, in
`data/suburbs.json`, with the real name beside each. The [studio](land.md) shows them on the page of their district.
What they are known for is invented. It is not the history of the real places.

**Port City and the container terminals are in the game**, although neither existed in the period. The
terminals stay open land, not divided into parcels ([land.md](land.md)).

## Landmarks

Buildings that matter to people today stay, even when they are younger than the period: the Old
Parliament, Red Mosque, Town Hall, Lighthouse, National Museum and others. Modern places get a
colonial or Victorian building in their place. The names we gave those are fine for now and may
change:

| Today | In the game |
|---|---|
| Lotus Tower | Beira Clock Tower |
| One Galle Face | Galle Face Arcade |
| Nelum Pokuna Theatre | Royal Opera House |
| BMICH | Exhibition Palace |
| Premadasa Stadium | Cricket Ground |
| Colombo City Center | Colombo Emporium |

## Made for a district

Buildings of our own, from design sheets. They stand for nothing in the real city.

| Building | District | Where it stands |
|---|---|---|
| Harbour Office | Port District | On eight plots along the water, from the old harbour to the river mouth. `data/placed.json` has the list ([density.md](density.md#a-model-on-several-plots)), and [3d-experiments/blender](../3d-experiments/blender/README.md) the model |

## Next

The land is laid out in the studio: districts, plots and parcels ([land.md](land.md)), and hotspots that the
first buildings gather around ([density.md](density.md)). The 3D city is built from them. New types of buildings
come next; [the generator](../3d-experiments/generator/README.md#not-there-yet) has the list.

## Open

- What do Port City and the container terminals look like in the mid 1800s? To be decided later.
- Do the railway and Fort station stay as they are, at the very end of the period?
- Do the walls of the old Fort come back, around Lantern Point?
- Red and banded brick around Lantern Point is a style of the late 1800s. Should it become plainer, with more
  limewash?

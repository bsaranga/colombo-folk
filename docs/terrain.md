# The land

Hills, streets, water, grass and trees of the 3D city. Nobody draws them: they follow from the real
heights and from what is built, and so from the [hotspots](density.md).

| | Where buildings crowd together | Where there are few |
|---|---|---|
| Streets | cobbles with a band of flagstones | narrow tracks of red earth, with ruts and ragged edges |
| Ground | bare earth, gardens behind the houses | grass, and leaves under the trees |
| Plants | a few | woods, open grass, and coconuts in rows |

The streets themselves are the real ones. Main roads outside the town get a row of trees on both sides.
Terminals and quays stay open.

The land ends sharply at the edge of the playable area (`data/region/playable-area.geojson`). Nothing is drawn beyond it:
no land, no water, no trees, only black (`OUTSIDE` in `web/wwwroot/js/components/city-scene.js`).

## How it is made

`scripts/generate-city.py` does it together with the buildings; `scripts/terrain.py` holds the rules.

1. **Heights.** `data/region/relief.png` has the real heights, without the roofs and trees of today. They are
   made 1.7 times as high, because Colombo is so flat that hills are easy to miss. Water is at 0, railways
   are smooth, and landmarks get level ground.
2. **How closely it is built.** The share of the ground under buildings, over about 70 metres. Below 5% all is
   green, above 17% all is paved.
3. **Pictures of each square.** Small ones that say how far each point is from the edge of a street and of the
   water, and how paved, green and sandy it is. The browser lays cobbles, earth or grass accordingly, so a
   picture with one pixel to the metre is sharp from close by.
4. **Plants.** Each square lists its trees and its undergrowth: place, kind, size and turn. Nothing grows in a
   house, a street, water or a railway.
5. **Buildings stand on it.** The floor is level with the street in front, on a stone foundation that reaches
   down to the ground behind.

The same settings give the same land.

## The water

The sea and all other water look and move differently. `scripts/waters.py` tells them apart and writes two small pictures
of the whole city: when the crests of the waves arrive, and what colour the water is.

| | The sea | Lakes, canals, ponds and the river |
|---|---|---|
| Waves | swell from the south-west, every 9 seconds. It slows down in shallow water, turns towards the beach and goes round the breakwaters | ripples only |
| At the edge | waves break 25 to 90 metres out, leave foam behind and run up the sand | still |
| Colour | blue, turquoise over the sand, brown where the river comes out | darker: petrol and moss green in Beira Lake, olive in the canals, brown in the river, and every pond has its own |
| Sheltered | harbour and the water behind the breakwaters: no breakers, greener | |

**Reflections.** When the camera looks down at less than 36°, buildings and trees are mirrored in the water, fully from 26° down.
`web/wwwroot/js/city/mirror.js` draws the city once more for that, from below the water, in a picture half as wide and high as the screen (a third on
phones). The ripples bend it, so it is clear in the canals and broken in the surf. It is only drawn again when something moves, and not at all from higher up
or without water in view. Hills and banks are not mirrored.

The pictures of the small waves and the foam are made by `python3 scripts/draw-waves.py` and are in git.

While nothing else moves, the water is drawn 30 times a second, and only if there is water at least 50 metres wide on
screen. It stands still for people who have asked their device for less motion.

## Change it

These are at the top of `scripts/terrain.py`. Run `python3 scripts/generate-city.py` afterwards, about a minute and a half, and restart the app.

| To change | Edit |
|---|---|
| How high the hills are | `RISE` |
| Where cobbles begin | `VILLAGE`, `TOWN`: the shares of ground that are built on |
| How much is open grass or coconuts | `MEADOW`, `GROVE` |
| How narrow dirt tracks are | `TRACK` |
| How many trees to the hectare | `trees` and `bushes` in `_cover` |
| The pictures of the ground | [`library/textures/`](../3d-experiments/library/textures/README.md) |
| The plants | [`library/plants/`](../3d-experiments/library/plants/README.md) |
| Where the swell comes from, how far its waves are apart, the colours of the water | the top of `scripts/waters.py` |
| How often waves come | `SWELL` at the top of `web/wwwroot/js/city/ground.js`. Only needs a refresh |
| How far out they break, how much foam | `breaks` and `much` in the shader, same file |
| How bright buildings are in the water | `VIVID`, same file |
| From which angle the water reflects, how sharply | `FADES` and `SHARE` at the top of `web/wwwroot/js/city/mirror.js`. Only needs a refresh |
| Other colours and edges | the shader in `web/wwwroot/js/city/ground.js`. Only needs a refresh |

`python3 scripts/test_terrain.py` checks the result.

## In the browser

`web/wwwroot/js/city/ground.js` draws the land, `plants.js` what grows on it and `mirror.js` what the water reflects.

- The whole region is there from the start with little detail. The triangles at its edge are cut along the boundary itself, so the edge is straight from close by too.
- Squares of 1 km get their own pictures near the camera.
- Near the camera a tree is a model of 400 to 600 triangles. Farther away it is a single card that faces the viewer
  and shows the tree from the nearest of 40 directions. Very far away some are left out.
- Undergrowth is only loaded near the camera.

## Heights: source and credit

`python3 scripts/extract-relief.py` makes `data/region/relief.png` from the Copernicus 30 m model. It is in git, so this
is only needed when the region moves. The licence is free for any use and asks for the credit in the footer of the page.

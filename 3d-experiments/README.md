# 3D buildings

Colonial buildings for the 3D game, generated from a plot outline and a few choices. Dutch and British styles, as mixed in Ceylon.

![A street in Pettah, generated from the map](generator/docs/pettah.webp)

| Folder | What is in it |
|---|---|
| [generator/](generator/README.md) | Recipe in, `.glb` out. **Start here.** |
| [landmarks/](landmarks/README.md) | Sixteen buildings modelled by hand |
| [blender/](blender/README.md) | Detailed buildings made in Blender from design sheets, with light versions for the game: the Harbour Office, for the Port District |
| [library/references/](library/references/README.md) | 45 photographs of real buildings, by element, with what to take from each |
| [library/textures/](library/textures/README.md) | Free (CC0) textures and the script that fetches them |
| [library/models/](library/models/README.md) | Free (CC0) street things: lamps, carts, casks, plants, each for three distances |
| [library/plants/](library/plants/README.md) | Trees and undergrowth, for near and far |
| `library/sky.py` | Makes the sky that lights everything, from a free (CC0) photograph |
| [viewer/](viewer/) | Shows the results in three.js, as the game will |

## Try it

```sh
python3 -m pip install shapely jsonschema numpy pillow scipy
cd generator
python3 generate.py build recipes/*.json
python3 ../viewer/serve.py
```

- <http://localhost:8770> one building; choose the view and level of detail, or add street things
- <http://localhost:8770/gallery.html> every window, door, column, moulding, street thing and surface by itself
- <http://localhost:8770/sheet.html> all of them side by side
- <http://localhost:8770/block.html> those with map coordinates, in their real places

`serve.py --lan` also serves phones on the same network.

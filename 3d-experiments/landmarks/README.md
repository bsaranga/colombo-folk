# Landmarks

Sixteen buildings modelled by hand, each on its real plot. They use the walls, windows and roofs of the [generator](../generator/README.md), plus domes, towers and porticoes from `model.py`.

![All sixteen](landmarks.webp)

**Kept** (`kept.py`): Old Parliament, Lighthouse, Fort Railway Station, Red Mosque, National Museum, Town Hall, St Anthony's Shrine, Independence Memorial Hall, Seema Malaka, Galle Face Hotel. The Old Dutch Hospital and the Secretariat are generator recipes: `dutch-hospital.json`, `secretariat.json`.

**Imagined** (`imagined.py`), in place of something modern:

| Today | In the game |
|---|---|
| Lotus Tower | Beira Clock Tower, 61 m |
| One Galle Face | Galle Face Arcade |
| Nelum Pokuna Theatre | Royal Opera House |
| BMICH | Exhibition Palace |
| Premadasa Stadium | Cricket Ground |
| Colombo City Centre | Colombo Emporium |

## Change or add one

1. Write a function with `@landmark("its-name", osm="w123", faces=90)`: the footprint it stands on, and the compass direction of its front. It gets the level and the plot, and returns a `Model`.
2. Make it and look at it:

   ```sh
   python3 make.py its-name
   python3 ../viewer/serve.py          # http://localhost:8770
   ```

3. Its name and text are in `data/landmarks.json` (then run `scripts/generate-map.py`).
4. Put it in the city with `scripts/generate-city.py`, and restart the app.

`near` is for close up. `far` is what players see most, so keep it under a fifth of the triangles. `python3 test_landmarks.py` checks both.

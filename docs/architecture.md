# Architecture

The server sends HTML. That HTML carries both the data and the links and forms for
whatever the player may do next, so the browser never needs to know the rules.

## Principles

The [README](../README.md#architectural-philosophy) gives the philosophy. In practice:

- **Try the plainest thing first:** a link or form, then htmx, then a web component. Move
  on only when the simpler one cannot do the job.
- **Two JavaScript libraries: htmx for the hypertext, three.js for the 3D city.** Before adding another, consider writing the small part we need. If
  a library is still the better choice, say why.
- **No React, no virtual DOM, no client-side store.** That includes wrappers that bring them
  to three.js, such as React Three Fiber.
- **The server owns the state.** What the player sees and may do next is in the HTML it
  sends. The browser does not keep its own copy of game data or work out the rules.
- **Cookies are for preferences and settings only,** never for game state. There are none so far.
- **Passing state may live in a component,** such as where the camera is or which tiles have
  loaded. It is lost on reload, and nothing in the game may depend on it.
- **Use HTTP as designed.** Each thing has its own URL, `GET` never changes anything, and
  methods, status codes and caching headers mean what the standard says.

## One URL, one page

| URL | Panel shows |
|---|---|
| `/` | nothing |
| `/places` | every place |
| `/places/{slug}` | one place and its neighbours |
| `/buildings/{slug}` | one building and its neighbours |

In development there is also the studio, which works on a flat map: `/studio/land` divides the land
([land.md](land.md)), and `/studio/density` says where the first buildings go ([density.md](density.md)).
`/studio` leads to the land.

Opened directly, each URL is a full page: the city with that panel. When htmx asks
for the same URL it sends `HX-Request-Type: partial` and gets only the panel, since
the city on screen is still good. Both use the same template, so they cannot drift.
Links are real links: they can be shared and Back works. Without JavaScript the links
still work, but there is no city to see.

## The 3D city

`scripts/generate-city.py` makes it: real streets and water, [landmarks modelled by hand](../3d-experiments/landmarks/README.md),
and generated buildings on the plots between the streets. Today's buildings are not used. `scripts/seeds.py` decides
what stands where, from the districts, plots and hotspots of the studio ([density.md](density.md)).
The land follows from that: cobbles where buildings crowd together, dirt tracks between trees where they do not ([terrain.md](terrain.md)).
`python3 scripts/test_city.py` and `test_terrain.py` check the plan.

These rules keep three.js a renderer and the server in charge. So far only the landmarks and the buildings in `web/Data/buildings.json` are links. The generated
buildings are scenery, and nothing changes while you look.

- **The HTML describes the city, three.js draws it.** Everything a player can act on is a
  real link inside one web component, with what is needed to draw it:

  ```html
  <city-scene>
    <a href="/buildings/pettah-shop" hx-get="/buildings/pettah-shop"
       data-at="412 -96 11 20" data-model="pettah-shop" data-condition="worn">Pettah shop</a>
  </city-scene>
  ```

  `data-at` is metres east and north of the map origin, height and radius. The model and the
  condition are a sketch.
- **Tapping a building follows its link.** The component finds the building under the finger
  and clicks its `<a>`. htmx loads the panel and changes the URL, so links can be shared, Back
  works, and keyboards and screen readers have the same links.
- **Changes arrive as HTML.** After a purchase or a repair the server sends the changed link,
  htmx swaps it in, and the component redraws that building. htmx never swaps the canvas.
- **The scene is never the source of truth.** It can be thrown away and rebuilt from the HTML
  at any time. Camera, animation, loaded models and levels of detail live in the component
  and are lost on reload.
- **No rules in the scene.** It does not know prices, owners or what is allowed. If a building
  looks worn, that is because the HTML says so.
- **Scenery comes as static files:** ground, roads and street things that nobody can act on,
  like pictures on a page.
- **Only what is near is loaded.** The city comes in squares, one file each:

  | | Square | Shown |
  |---|---|---|
  | The land and its streets | 1 km | the whole region at once with little detail; in detail near the camera |
  | Trees | 1 km | around the middle of the view; models near the camera, flat cards farther away |
  | Undergrowth | 1 km | near the camera |
  | Buildings as bare walls and roofs | 1 km | around the middle of the view |
  | Buildings with windows and doors | 250 m | near the camera, in place of the bare ones; let go of when it leaves |

  A landmark has a simple model, and a detailed one that is fetched when the camera comes close.
  A building that stands on several plots ([density.md](density.md#a-model-on-several-plots)) has three, each fetched once. `city/copies.js` draws
  all copies together, each flag waving at its own moment.
- **No build step.** three.js is served from our own files, like htmx, and loaded as plain
  modules.

## Where things go

```
web/World/       places and suburbs: data, endpoints, view models
web/Buildings/   buildings that players can open
web/City/        what the page of the 3D city needs
web/Studio/      districts, plots and parcels (land.md), hotspots (density.md); development only
web/Rendering/   Liquid templates to HTML, colour schemes, file addresses
web/Views/       templates
web/wwwroot/js/  main.js, components/ (web components), city/ (land, plants and repeated buildings of the 3D city), three/ (r188), htmx 4.0.2, and studio/ for its flat map
```

- **View models decide, templates display.** Links and wording come from C#.
- **Templates escape by default.** `| raw` is only for our own artwork and layouts,
  never for anything a player typed.
- **JavaScript is for the camera and the drawing.** Pan, zoom, loading what is on screen,
  label overlap and the coordinate readout need an answer within a frame. Everything else
  goes to the server.

## Client-side behaviour

It lives in web components, one per file in `web/wwwroot/js/components/`:

| Element | Does |
|---|---|
| `<city-scene start>` | the 3D city: camera, light, loading, and the signs over places; surrounds the page |
| `<map-focus href>` | points the city at a place while it is on the page |
| `<city-chart src>` | the small map: where the view is and what it shows; click or drag to go there |
| `<city-compass>` | the compass: its card turns with the view, its button turns the view to the north |

The chart and the compass know the view only from the event `city:view`, which `<city-scene>` sends whenever it changes.
Their frame and case are pictures made by `scripts/draw-instruments.py`; the map in the frame is the studio's, in other colours (`city.css`).

The studio's flat map has its own, in `web/wwwroot/js/studio/`:

| Element | Does |
|---|---|
| `<city-map>` | the camera: pan, zoom, start view, readout; surrounds everything below |
| `<map-ground>` | loads the ground tiles on screen and joins them |
| `<map-world>` | the density, the names, and what is being drawn; hides names that would overlap |
| `<mini-map>` | the overview; click or drag to move |
| `<land-plots>` | draws plots and parcels on a canvas, and opens the one that is tapped |
| `<land-focus>` | marks a plot while it is on the page |
| `<district-outline>` | draws the line round a district and writes it into the form |
| `<hotspot-circle>` | places a hotspot, sets its spread, and writes both into the form |

- **The server renders the content; a component adds behaviour to it.** No shadow DOM, so
  htmx, the stylesheets and the server's HTML work inside components as anywhere else.
- **The server steers the city with HTML.** A panel that contains `<map-focus>` moves the
  camera when htmx swaps it in, and lets go when it is swapped out.
- **Parts of the flat map talk to the map, not to each other.** A part extends `MapPart`, which gives it
  `this.map`, `this.on(...)`, a listener that ends when the element leaves the page, and `this.drag(...)` for knobs.
  The map's methods and events are listed at the top of `city-map.js`.
- **Replacing the whole flat map** is also fine: target and select `city-map`. The new one looks
  at the same ground. Going back does the same, because that may be to another section; `hx-history-elt`
  has to be around `city-map`, not on it, or htmx keeps the old one. htmx settling is off (`_layout.liquid`), as it would undo what the
  components set on it.
- **Not inside SVG.** Browsers do not allow custom elements there, so `<map-world>` looks
  after all names at once.
- **To add one:** create the file, call `customElements.define`, and import it in
  `main.js`. Import by plain relative path; the import map made by `Assets.cs` adds the
  version. There is no build step.

## Adding a feature

Buying a property, for example:

1. Add a folder such as `web/Properties/` for its data, rules and endpoints.
2. Have the place's view model include the purchase form only when this player can
   buy it. The template just prints it.
3. `POST /places/{slug}/purchase` checks the rules again, then returns the updated
   panel. For a plain form post, redirect with 303.
4. Return a refused purchase as 422 with the form and the reason. htmx error
   handling is set on `<body>` in `_layout.liquid`: other errors leave the page
   alone and show a message. Add an `hx-status:422` rule there with the first form.
5. Add antiforgery tokens with the first form that changes the game. There are none yet:
   the only forms are the studio's, which refuses requests from other sites.

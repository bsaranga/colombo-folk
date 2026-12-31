# Architecture

The server sends HTML. That HTML carries both the data and the links and forms for
whatever the player may do next, so the browser never needs to know the rules.

## Principles

The [README](../README.md#architectural-philosophy) gives the philosophy. In practice:

- **Try the plainest thing first:** a link or form, then htmx, then a web component. Move
  on only when the simpler one cannot do the job.
- **htmx is the only JavaScript library in the app.** Before adding another, consider
  writing the small part we need. If a library is still the better choice, say why.
- **three.js is agreed as the next one,** to draw the coming 3D game (the README says why).
  It is not in the app yet. It only draws: the server still owns the state and the rules.
- **The server owns the state.** What the player sees and may do next is in the HTML it
  sends. The browser does not keep its own copy of game data or work out the rules.
- **Cookies are for preferences and settings only,** never for game state. The only one so
  far is `side`, the side of the city the map is seen from.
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

`POST /settings/side` changes the side of the city the map is seen from. It sets a cookie
and answers 303 back to the page the player was on. It is an ordinary form; with htmx, the
new page's `<city-map>` replaces the old one and keeps looking at the same ground.

Opened directly, each URL is a full page: the map with that panel. When htmx asks
for the same URL it sends `HX-Request-Type: partial` and gets only the panel, since
the map on screen is still good. Both use the same template, so they cannot drift.
Links are real links: they can be shared and Back works. Without JavaScript the links and
an overview of the map still work, but the landmark pictures do not appear.

## Where things go

```
web/World/       places and suburbs: data, endpoints, view models
web/Buildings/   buildings and their pictures
web/Studio/      drawing slots, and painting them here or with an agent; development only (studio.md)
web/Rendering/   Liquid templates to HTML, colour schemes, file addresses
web/Views/       templates
web/wwwroot/js/  main.js, components/ (web components), projection.js, htmx 4.0.2
```

- **View models decide, templates display.** Links and wording come from C#.
- **Templates escape by default.** `| raw` is only for our own artwork and layouts,
  never for anything a player typed.
- **JavaScript is for the camera.** Pan, zoom, loading what is on screen, label overlap
  and the coordinate readout need an answer within a frame. Everything else goes to the
  server.

## Client-side behaviour

It lives in web components, one per file in `web/wwwroot/js/components/`:

| Element | Does |
|---|---|
| `<city-map>` | the camera: pan, zoom, start view, readout; surrounds everything below |
| `<map-ground>` | loads the ground tiles on screen and joins them |
| `<map-world>` | landmarks and buildings: pictures, labels, the selected place |
| `<mini-map>` | the overview; click or drag to move |
| `<map-focus href>` | points the map at a place while it is on the page |
| `<slot-outline>` | draws a slot in the studio and writes it into the form |

- **The server renders the content; a component adds behaviour to it.** No shadow DOM, so
  htmx, the stylesheets and the server's HTML work inside components as anywhere else.
- **Parts talk to the map, not to each other.** A part extends `MapPart`, which gives it
  `this.map` and `this.on(...)`, a listener that ends when the element leaves the page.
  The map's methods and events are listed at the top of `city-map.js`.
- **The server steers the map with HTML.** A panel that contains `<map-focus>` moves the
  map when htmx swaps it in, and lets go when it is swapped out.
- **Replacing the whole map** is also fine: target and select `city-map`. The new one looks
  at the same ground. htmx settling is off (`_layout.liquid`), as it would undo what the
  components set on it.
- **Not inside SVG.** Browsers do not allow custom elements there, so `<map-world>` looks
  after all landmarks at once.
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
   one form sets a harmless preference, and the studio refuses requests from other sites.

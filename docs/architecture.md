# Architecture

The server sends HTML. That HTML carries both the data and the links and forms for
whatever the player may do next, so the browser never needs to know the rules.

## One URL, one page

| URL | Panel shows |
|---|---|
| `/` | nothing |
| `/places` | every place |
| `/places/{slug}` | one place and its neighbours |
| `/buildings/{slug}` | one building and its neighbours |

Opened directly, each URL is a full page: the map with that panel. When htmx asks
for the same URL it sends `HX-Request-Type: partial` and gets only the panel, since
the map on screen is still good. Both use the same template, so they cannot drift.
Links are real links: they can be shared and Back works. Without JavaScript the links and
an overview of the map still work, but the landmark pictures do not appear.

## Where things go

```
web/World/       places and suburbs: data, endpoints, view models
web/Buildings/   buildings and their pictures
web/Rendering/   Liquid templates to HTML, colour schemes, file addresses
web/Views/       templates
web/wwwroot/js/  map.js (camera, loading tiles and pictures), projection.js, htmx 4.0.2
```

- **View models decide, templates display.** Links and wording come from C#.
- **Templates escape by default.** `| raw` is only for our own artwork and layouts,
  never for anything a player typed.
- **JavaScript is for the camera.** Pan, zoom, loading what is on screen, label
  overlap and the coordinate readout need an answer within a frame. Everything else goes to the server.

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
5. Add antiforgery tokens with the first form. There are none yet because nothing
   changes state.

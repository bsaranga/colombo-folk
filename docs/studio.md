# Studio

**The pictures it makes show on its own flat map only.** Players see the 3D city, where a studio
building is a generated one on the same plot once `scripts/generate-city.py` has run again.

Mark a slot on the map, say what goes there, and have it painted from both sides. The
studio is part of the app but only in development, and only for this computer, because it
writes to the project's own files: `dotnet watch --project web`, then **Studio** at the top.

## Making something

1. **New slot.** Give it a name, a kind and the sentence players will read.
2. **Draw it.** *Rectangle*: tap both ends of the front, then the depth. *Outline*: tap each
   corner, then right-click, tap the first corner again or press **Finish outline**.
   Stopping too early brings back the slot as it was. Afterwards drag a corner, the inside to move it all, or
   the yellow knob for the height. **Change front** moves the front to the next side.
3. **Write the prompt.** Say what it is and what it is made of: "a white colonial church with
   a red tiled gable roof and a bell tower at the front". Leave out the angle, the light and
   the painting style; the script adds those.
   Without more, the back is painted as a plain wall with a few small windows. That suits a
   church or an old house. For anything else, such as a glass building, end the prompt with
   `Back:` and describe the back in full, including its material and roof.
4. **Generate**, or **Send the agent** (below). Generate saves the slot and paints both sides, which takes about two minutes. Both
   appear on the map together. Generating again gives a new version.

| Kind | On the map |
|---|---|
| Building | a picture at true scale |
| Landmark | the same, with its name, and it grows as the map zooms out |
| Other | a piece of land, such as a garden or pond; painted without walls or a front |

## The agent

**Send the agent** makes the picture from photographs of the real place, through
[OpenRouter](https://openrouter.ai). It costs money and needs a key. Put this line in a file
called `.env` in the project's root folder, which git ignores:

    OPENROUTER_API_KEY=...

What it does:

1. **Research.** A text model gets the slot, its size and the compass direction of its walls. It
   searches Wikimedia Commons, Openverse and the web, looks at the photos, picks up to five, and
   writes what each side of the map should see. If the prompt is empty, it fills it in. If not,
   your prompt is followed.
2. **Painting.** The image model gets the template, the photos and the brief. The second side
   also gets the first painting.
3. **Checking.** The text model compares each painting with the slot and the photos, and can
   have it painted again once.

When it is finished, the panel shows the cost, what the agent had to guess, and links to the
photos. Sending it again keeps the research, unless the slot or the prompt has changed.

A run stops once it has cost a dollar. The last request can go a little over that, so set a
limit on the key at OpenRouter as well. From the command line:

    python3 scripts/asset-agent.py <slug>                   everything
    python3 scripts/asset-agent.py <slug> --brief-only      research only, the cheap part
    python3 scripts/asset-agent.py <slug> --research        research again
    python3 scripts/asset-agent.py <slug> --budget 0.50 --image-model openai/gpt-image-2.6-sunburst

To change the defaults, add any of these to `.env`. They are read at the start of every run, so
nothing needs a restart. The same names in the environment win over `.env`, and flags win over both.

    ASSET_BUDGET=0.50
    ASSET_TEXT_MODEL=anthropic/claude-sonnet-5.6
    ASSET_IMAGE_MODEL=google/gemini-nano-banana-3
The text model has to accept pictures and tools; the image model has to accept
several reference pictures.

- **Licences.** The agent prefers photos with an open licence, but may use others from web
  pages. `references.json` says which. Check it before publishing a picture.
- **Privacy.** The slot's name, position, size and prompt go to OpenRouter, and search words to
  the photo sites. Nothing else about the project does.

## What makes a good slot

- **Draw the real footprint.** The model fills the slot, whatever its shape.
- **The front matters.** The side of the map that sees it is painted first; the other side
  gets the back. Tall things at the front, such as a tower, then stand at the far end.
- **Walls that nearly face the viewer are hard.** The painting follows the slot, but its
  back may look like the front with the door walled up. Generate again, or paint it by hand.
- **Look at both sides** before keeping a picture. The model is small and can surprise.

## Files

| File | What it is |
|---|---|
| `data/slots/<slug>.md` | the slot: name, kind, height and corners at the top, then the prompt |
| `data/slots/work/<slug>/` | templates, raw paintings, and the agent's photos and brief; not in git |
| `data/assets/<slug>.webp`, `<slug>-larboard.webp` | the pictures, cut out |
| `web/Data/buildings.json`, `web/Data/sprites.json`, `web/wwwroot/sprites/` | what the game shows |

Commit all but the work folder. The slot files can be edited by hand. Changing a slot does
not change the map until it is generated again; deleting it takes its pictures off the map.

## How it works

- `<slot-outline>` draws on the map and writes the corners into the form.
- `Painter` runs `scripts/paint-slot.py` or `scripts/asset-agent.py`, one slot at a time, because the image model needs
  about 10 GB of memory. The page asks for progress every two seconds, then fetches the map.
- `scripts/slots.py` has what both share. It draws the slot as a plain block from the map's exact angle, the **template**,
  and the model paints over it. The back of a building also gets the painting of its
  front, so that both show the same thing. The two sides of a place are painted separately
  and only resemble each other. It then removes the background and corrects the scale and position
  by comparing the painting with the template.

It needs `python3` with Pillow, numpy, scipy and shapely, and
[mflux](https://github.com/filipstrand/mflux) on Apple silicon. Set `Studio:Python` in the
settings or `MFLUX` in the environment if they are installed somewhere else.

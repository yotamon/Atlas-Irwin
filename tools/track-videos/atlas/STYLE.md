# The Atlas Irwin look, for moving pictures

A working guide, drawn from the covers and the first track videos. It says what makes a video recognisably
Atlas Irwin and what must change every time. It is not an official brand book: the covers and Yotam decide.

## One family

Every video should look **printed, warm and played by hand**: illustrated retro-futuristic funk.

- **Ink on paper.** Solid warm blacks, off-white speckled paper, colour laid on as flat inks. Tone comes from marks
  (dots, lines, cuts), never from soft digital gradients or blur.
- **Musical things as the world.** Records, keys, knobs, speakers, strings and notes become suns, cities, seas, roads.
- **Two to four accent inks**, taken from that song's cover (`tv brief` lists them). The site's coral, teal, violet and
  lime are the family colours when the cover leaves room.
- **Bold shape first.** The picture must read as a black silhouette on a phone. Fine texture comes second.
- **Bending lines.** Op-art stripes, contour lines and ribbons that flex with the bass.
- **Name and title** only in the lettering of the cover (`atlas.cover.layout` lifts it). Never set in a font, never a
  redrawn logo.

## Never the same video twice

`look.json` records six choices: world, ground, technique, movement, drawing, opening. `tv brief` shows which were
used and suggests combinations far from all of them. `tv review` fails when four of the six match one earlier video, or when the
picture as a whole is as close to an earlier video as two versions of the same one.

A new video needs a new **idea**, not a new colour. Do not copy scenes from an earlier video. The kit shares how ink
behaves, not what is drawn.

## What makes it look professional

1. One idea that can be said in a sentence, and that belongs to this song only.
2. A reason for every shot. Long looks in quiet parts, quicker ones after the drop.
3. The music drives something specific: this bass bends that hill. Everything pulsing together looks cheap.
4. One clear focus per frame, with room around it. Check it at thumbnail size.
5. Movement that eases, overlaps and settles. Nothing slides at constant speed unless the world itself is moving.
6. Something for the ending: return to the first image, changed.
7. Clean edges at full size: cut-outs, seams, the corners of the frame.

## Avoid

Glossy 3D or chrome people, generic mirror balls, neon signs, photographic nightclub stock, lens flares, rainbow
everything, invented influencer faces, strobing, spectrum bars as decoration, glitch and zoom effects as filler.

## The vertical version

Composed for 1080x1920, not cropped. Something worth stopping for in the first second. Keep the subject and lettering
out of what Instagram covers: roughly the top 14%, the bottom 20% and the button column on the right
(`tv sheet ... reel --zones` shades them; Instagram moves these, so treat them as approximate).

## Order of work

Real song, idea, still pictures, **artist approval of the direction**, scenes, contact sheet, motion preview, `tv review`,
full render, delivery. A direction is cheap to change before the scenes exist and expensive after.

## The kit

- `AtlasLook` (`kit.py`): inks, paper and techniques ready in every shader. In a scene, `ink(q, w, tone)` returns how
  much ink lands on a pixel; marks keep their printed size at any zoom.
- Techniques (`ink.py`): stipple, labyrinth, halftone, engraving, woodcut, crosshatch, mezzotint. Use one, at most two.
- `hold = 2` draws on twos, for a hand-animated feel. `Cut(..., shutter=4)` adds true motion blur, at four times the
  render time.
- `cover.py`: finds the art and lettering of a house-layout cover, reads its inks, enlarges and cuts out figures.

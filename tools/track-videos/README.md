# Track videos

Tooling for Atlas Irwin track videos: a song and a cover go in, a finished full video and a vertical
Reels/Stories version come out. It runs headless on CPU, so a cloud session is enough.

This is a standalone Python tool. It is not part of the Ensemblis app or of the
[Video Director](../../docs/video-director.md), and nothing in the app imports it.

## What is shared and what is not

Every video must look completely different from the others, so the line is strict:

| The engine does this every time (`trackvideo/`) | Each video invents this (`video.py`, `scenes/`, `prepare.py`) |
| --- | --- |
| Tempo, beat grid, drift, song structure, where to cut | The idea |
| Per-frame signals: kick, mids, highs, energy, spectrum, notes | What reacts to them, and how |
| Shots, cameras, transitions timing, several cuts of one song | Scenes, shaders, palette, transitions, texture, framing, lettering |
| Contact sheets, stills and quick previews with sound | How the cover is taken apart |
| Parallel rendering that resumes, and partial re-renders | The edit: which shot on which beat |
| Muxing, audio swap, phone-sized files, final checks | |

If a helper draws something, it belongs to a video, not to the engine. Do not copy scenes from an earlier video
into a new one.

## Making a video

```bash
tools/track-videos/setup.sh          # once per machine
cd tools/track-videos

./tv new ~/videos/my-song --title "My Song" --audio song.wav --cover cover.png
./tv analyze ~/videos/my-song        # tempo, structure, beats worth cutting on
#   check bpm and beat0 in song.json, then design: prepare.py, scenes/, video.py
./tv prepare ~/videos/my-song        # cover -> layers
./tv sheet   ~/videos/my-song full   # one frame from the middle of every shot
./tv still   ~/videos/my-song full 64
./tv preview ~/videos/my-song full 48:64   # low resolution, with sound: judge the motion
./tv render  ~/videos/my-song all
./tv deliver ~/videos/my-song all --out ~/finished
```

`render` works in six-second pieces. Run it again after an interruption and it continues. After any change it starts
over, unless you say the change is contained: `--redo 48:64` re-renders only those beats, and `--keep` only fills in
missing pieces.

`deliver` writes a best-quality file and a phone file under 25 MB, and refuses to save either one if the size, frame
count, sound length or colour tags are wrong, or if there is silence or an unexpected black stretch.

`deliver --audio final.wav` swaps in the final master without rendering again. It checks that it is the same mix and
corrects a different start offset.

## A project

- `song.json`: title, files, `bpm`, `beat0` (seconds of a downbeat) and optionally `warp` for a drifting tempo.
- `prepare.py`: optional; gets `COVER` and `LAYERS` and writes layers.
- `video.py`: defines `LOOK` (a `trackvideo.Look`) and `CUTS`. The two standard cuts are `full` (1920x1080) and `reel`
  (1080x1920, about 32 s around a drop). Recompose the vertical one for the tall frame; do not crop the wide one.
- `scenes/`: shaders. The engine sets `uT uB uK uM uH uE uFr uFps uAR uPx uCam uP` and the tables `tEnv tSpec tCqt`;
  see `trackvideo/look.py` for what they hold and for optional lookup helpers.

Layers, analysis and rendered pieces live in `~/.cache/trackvideo` and can always be rebuilt.

## What does not go in this repository

The repository is public. Never commit audio, cover files, rendered videos, or the project of an unreleased song: its
title and artwork would leak. Those projects stay in private storage, and `tv` works on a project in any folder.
A project may move into `videos/` after the song is out, without `inputs/`.

`videos/love-like-this` is the worked example. To run it, put the song and cover in its `inputs/` folder.

## Lessons already paid for

- One clear idea per video, long shots, and everything built from the cover art. No filler effects.
- Draw print texture and grain at a fixed screen size whatever the zoom, or it shimmers.
- Render at twice the size (`supersample=2`) for fine line work.
- Look at the edges of cut-out layers at full size before the long render. That is where leftovers hide.
- Claude cannot hear the result, so someone should listen once before publishing.
- Rough cost on 4 cores: a 32 s Reel takes about 5 minutes including encoding, a detailed full song up to 45.

## Tests

```bash
tools/track-videos/setup.sh pytest
~/.cache/trackvideo/venv/bin/python -m pytest tools/track-videos/tests
```

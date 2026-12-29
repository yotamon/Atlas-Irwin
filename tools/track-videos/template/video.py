"""Replace this line with the video's one idea.

The template only shows the flat cover, on purpose: the look has to be invented for each song.
Start from brief.md (`tv brief`), choose the axes in look.json, then design.
"""
import cv2

from atlas import AtlasLook
from trackvideo import Cut, Shot


class LOOK(AtlasLook):
    # technique, second_technique, ink_colour, paper_colour, colours, hold: choose them for this song (atlas/STYLE.md).
    def load(self, r):
        super().load(r)
        r.image("tCover", cv2.imread(str(self.layers / "cover.png")))


# Shots are in beats. brief.md has a first pass at the edit; cut on the changes `tv analyze` lists.
FULL = [
    Shot(-8, "placeholder"),
]
# Every full video also gets a vertical version: about 32 s around a drop, recomposed rather than cropped.
VERTICAL = [
    Shot(0, "placeholder"),
]
CUTS = [
    Cut("full", 1920, 1080, FULL, label="full video, 1080p"),
    Cut("reel", 1080, 1920, VERTICAL, start=0, end=64, audio_fade_in=0.04, audio_fade_out=1.6, label="Reels and Stories"),
]

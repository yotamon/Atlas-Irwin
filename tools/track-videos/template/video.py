"""Replace this line with the video's one idea.

The template only shows the flat cover, on purpose: the look has to be invented for each song.
"""
import cv2

from trackvideo import Cut, Look, Shot
from trackvideo.look import AUDIO_GLSL


class LOOK(Look):
    def load(self, r):
        r.image("tCover", cv2.imread(str(self.layers / "cover.png")))

    def scene(self, name):
        return "#version 330\n" + AUDIO_GLSL + (self.root / "scenes" / f"{name}.glsl").read_text()


# Shots are in beats. Cut on the changes `tv analyze` lists.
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

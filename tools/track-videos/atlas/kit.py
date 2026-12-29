"""AtlasLook: a Look with the print craft, inks and paper wired in. Scenes are still entirely yours."""
from __future__ import annotations

from pathlib import Path

import numpy as np

from trackvideo.look import AUDIO_GLSL, Look

from . import ink

HERE = Path(__file__).resolve().parent

# Site tokens. Covers may mix their own versions; see STYLE.md.
FAMILY = {"ink": "111111", "paper": "f4eddd", "lime": "b6ff3b", "coral": "ff7b73", "teal": "0fa9a2",
          "violet": "5f46b7", "gold": "e0a63a", "magenta": "d23690", "blue": "2a5fb0", "orange": "ef7350"}


def rgb(colour: str) -> tuple[float, float, float]:
    h = FAMILY.get(colour, colour).lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


class AtlasLook(Look):
    """Set these, put shaders in scenes/<name>.glsl, and optionally scenes/common.glsl and scenes/post.glsl.

    A scene file is GLSL with a ``vec3 scene(vec2 p)`` function; p is (-aspect..aspect, -1..1) with y up.
    """

    technique = "labyrinth"
    second_technique: str | None = None
    ink_colour = "ink"
    paper_colour = "paper"
    colours: tuple[str, ...] = ("coral", "teal", "violet", "lime")  # up to six; C[0], C[1], ... in shaders

    def __init__(self, *args):
        super().__init__(*args)
        self.post = self.shader("post") or self.post

    def shader(self, name: str) -> str:
        """scenes/<name>.glsl, preferring <name>_vertical.glsl in a vertical cut."""
        for n in ([f"{name}_vertical"] if self.vertical else []) + [name]:
            path = self.root / "scenes" / f"{n}.glsl"
            if path.is_file():
                return path.read_text("utf-8")
        return ""

    def scene(self, name: str) -> str:
        body = self.shader(name)
        if not body:
            raise FileNotFoundError(f"scenes/{name}.glsl is missing")
        return "\n".join(["#version 330", "in vec2 vP; out vec4 O;", AUDIO_GLSL, (HERE / "ink.glsl").read_text(),
                          self.shader("common"), body, "void main(){O=vec4(scene(vP),1.);}"])

    def load(self, r) -> None:
        for name, technique in (("tInk", self.technique), ("tInk2", self.second_technique or self.technique)):
            r.image(name, (ink.tile(technique) * 255).round().astype(np.uint8), mipmaps=False, repeat=True)
        r.image("tPaper", ink.paper(self.cut.width, self.cut.height))

    def uniforms(self, f) -> dict:
        inks = [rgb(c) for c in self.colours]
        inks += [inks[-1]] * (6 - len(inks))
        return dict(INK=rgb(self.ink_colour), PAPER=rgb(self.paper_colour), C=inks)

    def post_uniforms(self, f) -> dict:
        return dict(INK=rgb(self.ink_colour), PAPER=rgb(self.paper_colour))

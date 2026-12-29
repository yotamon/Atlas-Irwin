"""The seam between the engine and one video. Subclass Look in the project's video.py."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from .timeline import Cut, Shot, Song, keyframes

if TYPE_CHECKING:
    from .renderer import Renderer


@dataclass
class Frame:
    """Everything known about the moment being drawn."""

    n: int  # frame number in the song
    t: float
    beat: float
    kick: float
    mid: float
    hi: float
    energy: float
    hits: tuple[float, ...]  # kick, snare or clap, hat, bass: exactly on each hit, then fading
    bounce: tuple[float, ...]  # the same as a spring being pushed: swings past zero and settles
    shot: Shot
    cut: Cut
    song: Song


# Plain cross-fade between shots and nothing else. No grain, frame or grading: those are style.
PLAIN_POST = """#version 330
in vec2 vP; out vec4 O; uniform sampler2D tA,tB; uniform float uMix,uAR;
void main(){vec2 uv=vec2(vP.x/uAR,vP.y)*.5+.5;O=vec4(mix(texture(tB,uv).rgb,texture(tA,uv).rgb,uMix),1);}
"""

# Shader access to the song. Optional: a look may include it or ignore it. No drawing in here.
AUDIO_GLSL = """
uniform float uT,uB,uK,uM,uH,uE,uFr,uAR,uPx,uFps; // seconds, beat, kick, mid, hi, energy, frame, aspect, pixel size, fps
uniform vec4 uCam,uP,uHit,uBounce; uniform sampler2D tEnv,tSpec,tCqt,tHits,tBounce; // uHit: kick, snare, hat, bass
// Each lookup takes "ago" in seconds, so shapes can carry the last moments of the song.
float agoRow(float ago,sampler2D s){return (max(uFr-ago*uFps,0.)+.5)/float(textureSize(s,0).y);}
vec4 envAt(float ago){return texture(tEnv,vec2(.5,agoRow(ago,tEnv)));}                       // kick, mid, hi, energy
vec4 hitAt(float ago){return texture(tHits,vec2(.5,agoRow(ago,tHits)));}
vec4 bounceAt(float ago){return texture(tBounce,vec2(.5,agoRow(ago,tBounce)));}
float specAt(float x,float ago){return texture(tSpec,vec2(clamp(x,.01,.99),agoRow(ago,tSpec))).r;} // x: 0 bass .. 1 treble
float noteAt(int i,float ago){return texture(tCqt,vec2((float(i)+.5)/36.,agoRow(ago,tCqt))).r;}    // i: semitones above C3
"""


class Look:
    """One video's visual identity. Nothing here has a default style; draw your own."""

    #: Final shader. Gets tA (this shot), tB (previous shot), uMix, uKind (Shot.transition), uSeed.
    post: str = PLAIN_POST
    #: Hold each drawing for this many frames, as in hand animation "on twos". The camera stays smooth.
    hold: int = 1

    def __init__(self, root: Path, layers: Path, cut: Cut, song: Song):
        self.root, self.layers, self.cut, self.song = root, layers, cut, song

    @property
    def vertical(self) -> bool:
        return self.cut.height > self.cut.width

    def load(self, r: "Renderer") -> None:
        """Upload textures with r.image(...) / r.data(...)."""

    def scene(self, name: str) -> str:
        """Complete fragment shader for a scene. vP is (-aspect..aspect, -1..1), y up."""
        raise NotImplementedError

    def camera(self, f: Frame) -> list[float]:
        return keyframes(f.shot.cam, f.beat)

    def uniforms(self, f: Frame) -> dict[str, Any]:
        """Extra or overriding uniforms for the scene shader. Unknown names are ignored."""
        return {}

    def meshes(self, f: Frame) -> dict[str, tuple[Any, Any, Any]]:
        """Shapes that bend, redrawn for every frame: {texture name: (positions, values, triangles)}.

        positions are 0..1 with y down, values are up to four numbers per point. The scene shader reads the values,
        smoothly spread over the bent shape, from that texture; alpha is 0 where the shape is not. Carrying picture
        coordinates instead of colours keeps the drawing sharp at any zoom (see atlas/puppet.py).
        """
        return {}

    def post_uniforms(self, f: Frame) -> dict[str, Any]:
        return {}

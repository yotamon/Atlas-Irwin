"""Headless OpenGL renderer: scene -> optional transition -> the look's post shader -> RGB frame."""
from __future__ import annotations

import math
from typing import Any

import moderngl
import numpy as np

from .look import Frame, Look
from .timeline import Cut, Song

VERTEX = (
    "#version 330\nin vec2 v;out vec2 vP;uniform float uAR;"
    "void main(){vP=v*vec2(uAR,1);gl_Position=vec4(v,0,1);}"
)


class Renderer:
    def __init__(self, look: Look, features: dict[str, np.ndarray], scale: float = 1.0, supersample: int | None = None):
        cut = look.cut
        self.look, self.cut, self.song, self.features = look, cut, look.song, features
        self.width, self.height = (max(2, round(v * scale / 2) * 2) for v in (cut.width, cut.height))
        self.supersample = supersample or cut.supersample
        self.aspect = cut.width / cut.height
        if math.isinf(cut.shots[-1].end):
            cut.shots[-1].end = self.song.beat(self.song.duration)
        self.ctx = moderngl.create_context(standalone=True, backend="egl")
        self._unit_limit = self.ctx.info["GL_MAX_TEXTURE_IMAGE_UNITS"]
        self._quad = self.ctx.buffer(np.array([-1, -1, 3, -1, -1, 3], "f4").tobytes())
        self.textures: dict[str, Any] = {}
        self._programs: dict[str, Any] = {}

        env = np.stack([features[k] for k in ("kick", "mid", "hi", "energy")], 1)
        self.data("tEnv", env[:, None, :])
        self.data("tSpec", features["spec"])
        self.data("tCqt", features["cqt"])
        # Projects analysed before hits existed keep working; run analyze again to get them.
        for name, key in (("tHits", "hits"), ("tBounce", "bounce")):
            self.data(name, features.get(key, np.zeros((len(features["kick"]), 4), "f4"))[:, None, :])
        self._meshes: dict[str, Any] = {}
        look.load(self)

        inner = (self.width * self.supersample, self.height * self.supersample)
        self._shot = [self._target(inner) for _ in range(2)]
        self._out = self._target((self.width, self.height))
        self._post = self._program(look.post)

    # -- textures -------------------------------------------------------------------------------
    def image(self, name: str, pixels: np.ndarray, mipmaps: bool = True, repeat: bool = False) -> None:
        """8-bit picture as OpenCV reads it (grey, BGR or BGRA). Shaders see RGB(A)."""
        a = pixels[..., None] if pixels.ndim == 2 else pixels
        if a.shape[2] >= 3:
            a = a[..., [2, 1, 0] + ([3] if a.shape[2] == 4 else [])]
        t = self.ctx.texture((a.shape[1], a.shape[0]), a.shape[2], np.ascontiguousarray(a).tobytes(), alignment=1)
        if mipmaps:
            t.build_mipmaps()
            t.filter = (moderngl.LINEAR_MIPMAP_LINEAR, moderngl.LINEAR)
            t.anisotropy = 4
        t.repeat_x = t.repeat_y = repeat
        self.textures[name] = t

    def data(self, name: str, values: np.ndarray) -> None:
        """Float table, rows are y. (rows, columns) or (rows, columns, channels)."""
        a = values[..., None] if values.ndim == 2 else values
        t = self.ctx.texture(
            (a.shape[1], a.shape[0]), a.shape[2], np.ascontiguousarray(a.astype("f4")).tobytes(), dtype="f4"
        )
        t.repeat_x = t.repeat_y = False
        self.textures[name] = t

    # -- drawing --------------------------------------------------------------------------------
    def _target(self, size: tuple[int, int]):
        t = self.ctx.texture(size, 3)
        t.repeat_x = t.repeat_y = False
        return t, self.ctx.framebuffer([t])

    def _program(self, fragment: str):
        p = self.ctx.program(vertex_shader=VERTEX, fragment_shader=fragment)
        return p, self.ctx.vertex_array(p, [(self._quad, "2f", "v")])

    def _run(self, program, target, uniforms: dict[str, Any], textures: dict[str, Any]) -> None:
        p, vao = program
        used = [n for n in textures if n in p]
        if len(used) > self._unit_limit:
            raise ValueError(f"shader uses {len(used)} textures, this machine allows {self._unit_limit}")
        for unit, name in enumerate(used):
            textures[name].use(unit)
            p[name].value = unit
        for name, value in uniforms.items():
            if name in p:
                u = p[name]
                # The compiler trims unused trailing array elements.
                u.value = value[: u.array_length] if getattr(u, "array_length", 1) > 1 else value
        target[1].use()
        vao.render()

    def _bend(self, name: str, positions, values, faces, size: int = 1024) -> None:
        points, values = np.asarray(positions, "f4").reshape(-1, 2), np.asarray(values, "f4").reshape(-1, np.shape(values)[-1])
        values = np.concatenate([values, np.zeros((len(values), 3 - values.shape[1]), "f4")], 1) if values.shape[1] < 3 else values
        key = (name, len(points), len(faces))
        if key not in self._meshes:
            texture = self.ctx.texture((size, size), 4, dtype="f4")
            texture.repeat_x = texture.repeat_y = False
            program = self.ctx.program(
                vertex_shader="#version 330\nin vec2 at;in vec3 v;out vec3 c;void main(){c=v;gl_Position=vec4(at*2.-1.,0,1);}",
                fragment_shader="#version 330\nin vec3 c;out vec4 O;void main(){O=vec4(c,1);}")
            buffer = self.ctx.buffer(reserve=len(points) * 20, dynamic=True)
            index = self.ctx.buffer(np.asarray(faces, "i4").tobytes())
            self._meshes[key] = (buffer, self.ctx.vertex_array(program, [(buffer, "2f 3f", "at", "v")], index),
                                 self.ctx.framebuffer([texture]))
            self.textures[name] = texture
        buffer, vao, target = self._meshes[key]
        buffer.write(np.concatenate([points, values[:, :3]], 1).astype("f4").tobytes())
        target.use()
        target.clear()
        vao.render()

    def _moment(self, n: float, index: int) -> Frame:
        t, F = n / self.song.fps, self.features
        k = min(int(n), len(F["kick"]) - 1)
        nothing = np.zeros((1, 4))
        both = (tuple(F[x][k].tolist()) if x in F else tuple(nothing[0]) for x in ("hits", "bounce"))
        return Frame(n, t, self.song.beat(t), *(float(F[x][k]) for x in ("kick", "mid", "hi", "energy")), *both,
                     self.cut.shots[index], self.cut, self.song)

    def _draw(self, f: Frame, target) -> None:
        name = f.shot.scene
        if name not in self._programs:
            self._programs[name] = self._program(self.look.scene(name))
        p = tuple(float(v(f.beat) if callable(v) else v) for v in f.shot.p)
        camera = tuple(self.look.camera(f))
        if self.look.hold > 1:
            # Hold from the start of the shot, so a cut never lands on a stale drawing.
            first = max(0, math.ceil(self.song.seconds(f.shot.beat) * self.song.fps - 1e-6))
            f = self._moment(max(first, f.n - (int(f.n) - first) % self.look.hold), self.cut.shots.index(f.shot))
        uniforms = dict(
            uT=f.t, uB=f.beat, uK=f.kick, uM=f.mid, uH=f.hi, uE=f.energy, uFr=float(f.n), uFps=float(self.song.fps),
            uAR=self.aspect, uPx=2 / (self.height * self.supersample),
            uCam=camera, uP=p, uHit=f.hits, uBounce=f.bounce,
        )
        uniforms.update(self.look.uniforms(f))
        for mesh, shape in self.look.meshes(f).items():
            self._bend(mesh, *shape)
        self._run(self._programs[name], target, uniforms, self.textures)

    def frame(self, n: int) -> np.ndarray:
        """Song frame n as an RGB array."""
        n = min(max(n, 0), self.song.frames - 1)
        index = self.cut.shot_index(self.song.beat(n / self.song.fps))
        if self.cut.shutter <= 1:
            return self._picture(n, index)
        # Half-open shutter, averaged as light rather than as pixel values. The shot is fixed, so cuts stay clean.
        light = sum((self._picture(n + i / self.cut.shutter / 2, index) / 255.0) ** 2.2 for i in range(self.cut.shutter))
        return ((light / self.cut.shutter) ** (1 / 2.2) * 255).round().astype(np.uint8)

    def _picture(self, n: float, index: int) -> np.ndarray:
        f = self._moment(n, index)
        shot, mix = f.shot, 1.0
        self._draw(f, self._shot[0])
        since = f.beat - shot.beat
        if index and shot.transition and since < shot.transition_beats:
            mix = max(since / shot.transition_beats, 0.0)
            self._draw(self._moment(n, index - 1), self._shot[1])
        uniforms = dict(
            uMix=mix, uKind=float(shot.transition), uAR=self.aspect, uT=f.t, uB=f.beat, uK=f.kick, uSeed=float(int(n) % 3)
        )
        uniforms.update(self.look.post_uniforms(f))
        self._run(self._post, self._out, uniforms, {"tA": self._shot[0][0], "tB": self._shot[1][0], **self.textures})
        raw = self._out[1].read(components=3, alignment=1)
        return np.frombuffer(raw, np.uint8).reshape(self.height, self.width, 3)[::-1]


def middle_beats(cut: Cut, song: Song) -> list[float]:
    """The middle of every shot inside the cut."""
    first, count = cut.frame_range(song)
    lo, hi = song.beat(first / song.fps), song.beat((first + count - 1) / song.fps)
    spans = [(max(s.beat, lo), min(s.end, hi)) for s in cut.shots]
    return [(a + b) / 2 for a, b in spans if b > a]

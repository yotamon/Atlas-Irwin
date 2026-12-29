"""Musical time: songs, shots and cuts. Everything a video schedules is written in beats."""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Callable

import numpy as np


@dataclass(frozen=True)
class Song:
    title: str
    bpm: float
    beat0: float  # seconds at which beat 0 (a downbeat) lands
    duration: float
    fps: int = 24
    artist: str = "Atlas Irwin"
    # Optional measured drift for tracks that are not on a rigid grid: (times, seconds late).
    warp: tuple[tuple[float, ...], tuple[float, ...]] | None = None

    @property
    def beat_seconds(self) -> float:
        return 60 / self.bpm

    @property
    def frames(self) -> int:
        return math.ceil(self.duration * self.fps)

    def beat(self, seconds: float) -> float:
        late = float(np.interp(seconds, *self.warp)) if self.warp else 0.0
        return (seconds - self.beat0 - late) / self.beat_seconds

    def seconds(self, beat: float) -> float:
        t = beat * self.beat_seconds + self.beat0
        if self.warp:
            for _ in range(4):
                t = beat * self.beat_seconds + self.beat0 + float(np.interp(t, *self.warp))
        return t

    def frame(self, beat: float) -> int:
        return round(self.seconds(beat) * self.fps)


@dataclass
class Shot:
    """One shot, from its beat until the next shot's beat."""

    beat: float
    scene: str
    cam: Any = (0, 0, 1, 0)  # one (x, y, zoom, rotation), or keyframes [(beat, x, y, zoom, rotation), ...]
    p: tuple = (0, 0, 0, 0)  # free scene parameters; each may be a function of the beat
    transition: int = 0  # 0 is a hard cut; other numbers mean whatever the look's post shader makes of them
    transition_beats: float = 1.0
    data: dict = field(default_factory=dict)  # anything else the look wants to know
    end: float = math.inf  # filled in by Cut


@dataclass
class Cut:
    """One deliverable edit, such as the full 16:9 video or the 9:16 Reel."""

    name: str
    width: int
    height: int
    shots: list[Shot]
    start: float | None = None  # beats; None means the start / end of the song
    end: float | None = None
    supersample: int = 2
    shutter: int = 1  # moments averaged per frame; 4 to 8 gives fast camera moves real motion blur, at that cost
    audio_fade_in: float = 0.0
    audio_fade_out: float = 0.0
    label: str | None = None  # used in the delivered file name

    def __post_init__(self) -> None:
        if not self.shots:
            raise ValueError(f"cut {self.name!r} has no shots")
        for a, b in zip(self.shots, self.shots[1:]):
            if b.beat <= a.beat:
                raise ValueError(f"cut {self.name!r}: shot at beat {b.beat:g} does not come after beat {a.beat:g}")
            a.end = b.beat
        self.shots[-1].end = self.end if self.end is not None else math.inf

    def frame_range(self, song: Song) -> tuple[int, int]:
        """First frame and frame count, in song frames."""
        first = 0 if self.start is None else song.frame(self.start)
        if self.end is None:
            return first, song.frames - first
        if self.start is None or song.warp:
            return first, song.frame(self.end) - first
        return first, round((self.end - self.start) * song.beat_seconds * song.fps)

    def shot_index(self, beat: float) -> int:
        return max((i for i, s in enumerate(self.shots) if s.beat <= beat + 1e-6), default=0)


def ease(x: float) -> float:
    x = min(max(x, 0.0), 1.0)
    return x * x * x * (x * (6 * x - 15) + 10)


def ramp(a: float, b: float, start: float, stop: float, power: float = 1) -> Callable[[float], float]:
    """A shot parameter that moves from start to stop between beats a and b."""
    return lambda beat: start + (stop - start) * min(max((beat - a) / (b - a), 0), 1) ** power


def keyframes(cam: Any, beat: float) -> list[float]:
    """Camera at a beat. Monotone cubic, so it never overshoots; zoom moves in log space."""
    from scipy.interpolate import PchipInterpolator

    if not isinstance(cam[0], (tuple, list)):
        return [float(v) for v in (*cam, *[0] * (4 - len(cam)))]
    k = np.array([list(row) + [0] * (5 - len(row)) for row in cam], float)
    if len(k) == 1:
        return k[0, 1:].tolist()
    v = k[:, 1:].copy()
    v[:, 2] = np.log(v[:, 2])
    # Two-key moves keep drifting a little past the last key, so a transition out never freezes.
    beat = min(max(beat, k[0, 0]), k[-1, 0] + 4)
    if len(k) == 2:
        out = v[0] + (v[1] - v[0]) * (beat - k[0, 0]) / (k[1, 0] - k[0, 0])
    else:
        out = PchipInterpolator(k[:, 0], v, axis=0)(min(beat, k[-1, 0]))
    out[2] = math.exp(out[2])
    return out.tolist()

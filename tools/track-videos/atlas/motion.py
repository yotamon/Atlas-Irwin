"""Movement with weight. Nothing real starts, stops or turns all at once."""
from __future__ import annotations

import math
from typing import Sequence


def spring(age: float, swings: float = 2.0, settle: float = 0.35) -> float:
    """0 at the moment of change, past 1, then settling on 1. age is in seconds."""
    if age <= 0:
        return 0.0
    k, w = 1 / settle, 2 * math.pi * swings
    return 1 - math.exp(-k * age) * (math.cos(w * age) + k / w * math.sin(w * age))


def poses(keys: Sequence[tuple[float, float]], beat: float, beat_seconds: float, swings: float = 1.1,
          settle: float = 0.28, wind_up: float = 0.12) -> float:
    """Move through key poses [(beat, value), ...], each struck on its beat.

    There is a small move the other way just before (wind-up), and an overshoot that settles after. Give a child part
    the same keys a fraction of a beat later than its parent, and the movement travels through the body.
    """
    value = keys[0][1]
    for (_, a), (at, b) in zip(keys, keys[1:]):
        # The body travels ahead of the beat so that it arrives with it.
        age = (beat - at) * beat_seconds + 0.16
        if age > 0:
            value += (b - a) * (spring(age, swings, settle) - wind_up * math.sin(math.pi * min(age / 0.12, 1)))
    return value


def sway(beat: float, every: float = 4.0, late: float = 0.0) -> float:
    """-1 to 1 and back in `every` beats, resting a little at both ends as a body does."""
    x = math.sin(2 * math.pi * (beat - late) / every)
    return math.sin(x * math.pi / 2) * 0.6 + x * 0.4


def drift(seconds: float, seed: float = 0.0) -> float:
    """Slow wandering in -1..1 that never repeats, for a camera held by a person or a figure standing still."""
    return (math.sin(seconds * 0.71 + seed * 5.1) + 0.6 * math.sin(seconds * 1.13 + seed * 2.3)
            + 0.3 * math.sin(seconds * 2.37 + seed * 7.7)) / 1.9

"""Print techniques as threshold tiles.

A tile holds every value 0..1 equally often, so inking where ``tone > tile`` covers exactly ``tone`` of the paper.
That makes the techniques interchangeable: same drawing, same shading, a different hand.
"""
from __future__ import annotations

import numpy as np

SIZE = 1024
TECHNIQUES = {
    "stipple": "hand-placed dots, like the skin on the Funkable cover",
    "labyrinth": "dots that join into fingerprint-like lines as the tone deepens",
    "halftone": "a regular screen-print dot at 45 degrees, for bold poster colour",
    "engraving": "flowing parallel lines that swell with the tone, like a banknote",
    "woodcut": "broken gouge marks, rough and physical",
    "crosshatch": "pen strokes in one direction, then a second direction for the darks",
    "mezzotint": "fine irregular grain, the softest and quietest option",
}


def _band(rng, centre: float, width: float, stretch: float = 1.0, angle: float = 0.0) -> np.ndarray:
    """Tileable noise with one dominant feature size, optionally stretched along a direction."""
    fx, fy = np.fft.fftfreq(SIZE)[None], np.fft.fftfreq(SIZE)[:, None]
    u, v = fx * np.cos(angle) + fy * np.sin(angle), -fx * np.sin(angle) + fy * np.cos(angle)
    r = np.hypot(u * stretch, v)
    return np.fft.ifft2(np.fft.fft2(rng.normal(size=(SIZE, SIZE))) * np.exp(-0.5 * ((r - centre) / width) ** 2)).real


def _rank(z: np.ndarray) -> np.ndarray:
    out = np.empty(z.size, "f4")
    out[z.ravel().argsort()] = np.linspace(0, 1, z.size)
    return out.reshape(z.shape)


def tile(technique: str, seed: int = 5) -> np.ndarray:
    """A seamless SIZE x SIZE threshold tile; marks are about 11 tile pixels apart."""
    rng = np.random.default_rng(seed)
    y, x = np.mgrid[:SIZE, :SIZE].astype("f4")
    turn = 2 * np.pi / SIZE
    wobble = _band(rng, 0.004, 0.003)
    wobble /= wobble.std()
    if technique == "stipple":
        import cv2

        # One jittered dot per cell, each a slightly different size, growing until they touch.
        n = 93
        cell = SIZE / n
        best = np.full((SIZE, SIZE), 1e9, "f4")
        ci, cj = np.floor(x / cell), np.floor(y / cell)
        jitter, size = rng.uniform(-0.33, 0.33, (2, n, n)), rng.uniform(0.0, 0.25, (n, n))
        for i in (-1, 0, 1):
            for j in (-1, 0, 1):
                a, b = (ci + i).astype(int) % n, (cj + j).astype(int) % n
                d = np.hypot(x / cell - ci - i - 0.5 - jitter[0][b, a], y / cell - cj - j - 0.5 - jitter[1][b, a])
                best = np.minimum(best, d + size[b, a])
        z = cv2.GaussianBlur(np.tile(best, (3, 3)), (0, 0), 0.8)[SIZE:2 * SIZE, SIZE:2 * SIZE]
    elif technique == "labyrinth":
        z = _band(rng, 1 / 11, 0.012)
    elif technique == "halftone":
        k = 66 * turn
        z = -(np.cos(k * (x + y)) + np.cos(k * (x - y)))
    elif technique == "engraving":
        z = np.cos(93 * turn * y + 1.5 * wobble) + 0.05 * _band(rng, 0.2, 0.1)
    elif technique == "woodcut":
        gouge = _band(rng, 1 / 13, 0.022, stretch=7.0)
        z = np.cos(82 * turn * y + 1.1 * wobble) + 1.15 * gouge / gouge.std()
    elif technique == "crosshatch":
        a = np.cos(64 * turn * (x + y) + 0.6 * wobble)
        b = np.cos(64 * turn * (x - y) - 0.6 * wobble)
        z = np.minimum(_rank(a), 0.42 + _rank(b))
    elif technique == "mezzotint":
        z = _band(rng, 1 / 5, 0.05) + 0.3 * _band(rng, 1 / 11, 0.03)
    else:
        raise ValueError(f"unknown technique {technique!r}; choose from {', '.join(TECHNIQUES)}")
    return _rank(z)


def paper(width: int = 1920, height: int = 1080, seed: int = 3, specks: int = 420, fibres: int = 0) -> np.ndarray:
    """Paper texture. In shaders, tPaper.g is the tooth and tPaper.r the printed specks and fibres."""
    import cv2

    rng = np.random.default_rng(seed)
    marks = np.zeros((height, width), np.uint8)
    for _ in range(specks):
        at = int(rng.integers(0, width)), int(rng.integers(0, height))
        size = int(rng.integers(1, 5)), int(rng.integers(1, 4))
        cv2.ellipse(marks, at, size, float(rng.integers(0, 180)), 0, 360, 255, -1, cv2.LINE_AA)
    for _ in range(fibres):
        at, a = rng.uniform((0, 0), (width, height)), rng.uniform(0, 2 * np.pi)
        turnings = a + np.cumsum(rng.normal(0, 0.25, 12))
        line = at + np.cumsum(np.stack([np.cos(turnings), np.sin(turnings)], 1) * rng.uniform(2, 5), 0)
        cv2.polylines(marks, [line.astype(np.int32)], False, int(rng.integers(60, 160)), 1, cv2.LINE_AA)
    tooth = cv2.GaussianBlur(rng.normal(0, 1, (height, width)), (0, 0), 0.8)
    tooth = np.clip(tooth / tooth.std() * 42 + 128, 0, 255).astype(np.uint8)
    return np.dstack([tooth, tooth, marks])

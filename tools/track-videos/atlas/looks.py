"""Memory of earlier looks, so the next video can be told apart from all of them at a glance."""
from __future__ import annotations

import itertools
import json
import os
import random
from pathlib import Path

import numpy as np

from . import ink

RELEASED = Path(__file__).resolve().parent / "looks"
PRIVATE = Path("/mnt/project-files/track-videos/looks")  # unreleased songs; this repository is public

# The choices that make one video different from the next. Values may be extended when a new idea needs it.
AXES: dict[str, dict[str, str]] = {
    "world": {
        "architecture": "a place built from instruments",
        "figure": "a person or face, seen close or whole",
        "landscape": "hills, sea, sky and road made of musical things",
        "object": "one instrument or record, explored like a planet",
        "interior": "a room or machine we travel through",
        "pattern": "pure rhythm of shapes, almost abstract",
        "story": "a small character on a journey with a beginning and an end",
    },
    "ground": {
        "night": "deep purple or blue sky",
        "black ink": "black field, colour glowing out of it",
        "cream paper": "bare warm paper, ink only where it is needed",
        "flat colour": "one loud poster colour behind everything",
    },
    "technique": {k: v for k, v in ink.TECHNIQUES.items()},
    "movement": {
        "dive": "long moves into and out of the picture",
        "travel": "sideways through a continuous scene",
        "orbit": "turning around one thing",
        "assemble": "flat pieces slide, stack and unfold into the picture",
        "flow": "the camera rests while everything inside it streams",
        "grid": "the frame divides into panels that answer each other",
    },
    "drawing": {
        "smooth": "continuous motion",
        "on twos": "held drawings, hand-animated feel (hold = 2 or 3)",
    },
    "opening": {
        "framed cover": "starts on the printed cover",
        "detail": "starts on a mysterious close-up",
        "first line": "starts on empty paper and is drawn in front of us",
        "already moving": "starts in the middle of the action",
    },
}
WEIGHT = {"world": 3.0, "ground": 2.5, "technique": 1.5, "movement": 2.0, "drawing": 1.0, "opening": 1.0}
SIGNATURE_PARTS = {"colour": 0.45, "light": 0.15, "lines": 0.2, "detail": 0.05, "layout": 0.15}
# Measured on the first two videos: the wide and vertical versions of one video differ by 0.15 to 0.17,
# and the two videos differ by 0.24 to 0.33.
TOO_CLOSE = 0.20
NEAR = 0.30


def places() -> list[Path]:
    extra = os.environ.get("TRACKVIDEO_LOOKS")
    private = Path(extra) if extra else PRIVATE
    return [RELEASED] + ([private] if private.is_dir() else [])


def load() -> list[dict]:
    return [json.loads(p.read_text("utf-8")) | {"name": p.stem} for d in places() for p in sorted(d.glob("*.json"))]


def axis_distance(a: dict, b: dict) -> float:
    """0 when every choice is the same, 1 when none is."""
    return sum(w for k, w in WEIGHT.items() if a.get(k) != b.get(k)) / sum(WEIGHT.values())


def suggest(earlier: list[dict], seed: str, count: int = 3) -> list[dict]:
    """Combinations far from every earlier look, and from each other. The same song always gets the same ones."""
    rng = random.Random(seed)
    everything = [dict(zip(AXES, c)) for c in itertools.product(*AXES.values())]
    rng.shuffle(everything)
    taken = [e["axes"] for e in earlier if e.get("axes")]
    # Recent looks matter most to someone scrolling the channel, but none may be repeated.
    picks: list[dict] = []
    for _ in range(count):
        chosen = max(everything, key=lambda c: min((axis_distance(c, t) for t in taken + picks), default=1)
                     + 0.2 * np.mean([axis_distance(c, t) for t in taken + picks] or [1]))
        picks.append(chosen)
    return picks


def signature(frames: list[np.ndarray]) -> dict:
    """What a video looks like from across the room: colour, light, line directions, detail and layout."""
    import cv2

    colour, light, lines, detail, layout = np.zeros((6, 6, 6)), np.zeros(12), np.zeros(12), [], []
    for f in frames:
        small = cv2.resize(f, (160, 90) if f.shape[1] > f.shape[0] else (90, 160), interpolation=cv2.INTER_AREA)
        lab = cv2.cvtColor(small.astype("f4") / 255, cv2.COLOR_RGB2LAB).reshape(-1, 3)
        colour += np.histogramdd(lab, (6, 6, 6), ((0, 100.01), (-90, 90), (-90, 90)))[0]
        light += np.histogram(lab[:, 0], 12, (0, 100.01))[0]
        grey = cv2.cvtColor(small, cv2.COLOR_RGB2GRAY).astype("f4")
        gx, gy = cv2.Sobel(grey, cv2.CV_32F, 1, 0), cv2.Sobel(grey, cv2.CV_32F, 0, 1)
        size = np.hypot(gx, gy)
        lines += np.histogram(np.arctan2(gy, gx) % np.pi, 12, (0, np.pi), weights=size)[0]
        detail.append(float(size.mean()) / 255)
        grid = cv2.resize(small, (4, 4), interpolation=cv2.INTER_AREA)
        layout.append(cv2.cvtColor(grid.astype("f4") / 255, cv2.COLOR_RGB2LAB).ravel() / 100)
    share = lambda x: np.round(x.ravel() / max(x.sum(), 1e-9), 4).tolist()  # noqa: E731
    return {"colour": share(colour), "light": share(light),
            "lines": share(lines), "detail": round(float(np.mean(detail)), 4),
            "layout": np.round(np.mean(layout, 0), 3).tolist()}


def distance(a: dict, b: dict) -> float:
    """0 for the same picture, towards 1 for nothing in common."""
    part = {k: 0.5 * float(np.abs(np.subtract(a[k], b[k])).sum()) for k in ("colour", "light", "lines")}
    part["lines"] = min(1.0, part["lines"] * 3)
    part["detail"] = min(1.0, abs(a["detail"] - b["detail"]) / max(a["detail"], b["detail"], 1e-6))
    part["layout"] = min(1.0, float(np.abs(np.subtract(a["layout"], b["layout"])).mean()) * 3)
    return round(sum(w * part[k] for k, w in SIGNATURE_PARTS.items()), 3)


def remember(name: str, title: str, idea: str, axes: dict, sign: dict, released: bool) -> Path:
    where = places()[0 if released else -1]
    if not released and where == RELEASED:
        raise FileNotFoundError("an unreleased look needs a private folder: set TRACKVIDEO_LOOKS to one that exists")
    path = where / f"{name}.json"
    path.write_text(json.dumps({"title": title, "idea": idea, "axes": axes, "signature": sign}, ensure_ascii=False), "utf-8")
    return path

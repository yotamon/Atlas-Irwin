"""A critical first viewer. It watches every frame small and a sample at full detail, and says what looks wrong.

It cannot judge taste. It catches the things that make a video look amateur, unsafe, or like the previous one.
"""
from __future__ import annotations

import math
import multiprocessing
import os
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass

import cv2
import numpy as np

from trackvideo.project import Project
from trackvideo.renderer import Renderer
from trackvideo.timeline import Cut, Song

from . import cover, looks

SMALL = 144  # short side of the every-frame pass


@dataclass
class Finding:
    level: str  # "fix" must be solved, "look" deserves a human eye, "good" is reassurance
    text: str


_r: Renderer | None = None


def _start(root: str, name: str) -> None:
    global _r
    p = Project(root)
    c = p.cut(name)
    _r = Renderer(p.look(c), p.features, SMALL / min(c.width, c.height), 1)


def _watch(span: tuple[int, int]) -> tuple[np.ndarray, np.ndarray]:
    cells, frames = [], []
    for n in range(*span):
        f = _r.frame(n)
        linear = (f / 255.0) ** 2.2 @ [0.2126, 0.7152, 0.0722]
        cells.append(cv2.resize(linear.astype("f4"), (12, 12), interpolation=cv2.INTER_AREA))
        frames.append(cv2.resize(f, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA))
    return np.array(cells), np.array(frames)


def watch(project: Project, cut: Cut) -> tuple[np.ndarray, np.ndarray]:
    """Every frame of the cut: 12x12 light levels, and tiny RGB pictures."""
    first, count = cut.frame_range(project.song)
    workers = os.cpu_count() or 1
    step = math.ceil(count / workers)
    os.environ["LP_NUM_THREADS"] = "1"
    try:
        with ProcessPoolExecutor(workers, multiprocessing.get_context("spawn"), _start, (str(project.root), cut.name)) as pool:
            parts = list(pool.map(_watch, [(a, min(a + step, first + count)) for a in range(first, first + count, step)]))
    finally:
        del os.environ["LP_NUM_THREADS"]
    return np.concatenate([p[0] for p in parts]), np.concatenate([p[1] for p in parts])


def _swings(cells: np.ndarray) -> np.ndarray:
    """+1 or -1 where a cell has just completed a change of light of a tenth or more, 0 elsewhere."""
    n = len(cells)
    flat = cells.reshape(n, -1)
    out = np.zeros_like(flat, np.int8)
    for c in range(flat.shape[1]):
        x, turn, direction = flat[:, c], flat[0, c], 0
        for i in range(1, n):
            d = x[i] - turn
            if direction * d > 0:
                turn = x[i]
            elif abs(d) >= 0.1 and min(x[i], turn) < 0.8:
                direction, turn = int(np.sign(d)), x[i]
                out[i, c] = direction
    return out


def _spread(bad: np.ndarray, fps: int) -> list[float]:
    t = np.where(bad)[0] / fps
    return [float(v) for i, v in enumerate(t) if i == 0 or v - t[i - 1] > 0.5]


def flashes(cells: np.ndarray, fps: int) -> tuple[list[float], list[float]]:
    """Seconds with more than three flashes in one second over a quarter of the picture.

    The first list is strobing: the area changes together, which is what the photosensitivity guidelines limit.
    The second is busy movement: bold stripes passing by, where every part flickers in its own time. That is
    milder, but tiring. This is an approximation of the guideline and does not replace a certified test.
    """
    n, swings = len(cells), _swings(cells)
    window = max(1, round(fps / 12))
    together = np.zeros(n, int)
    last = 0
    for i in range(n):
        near = swings[max(0, i - window + 1):i + 1]
        for sign in (1, -1):
            # Passing stripes brighten one place while they darken another; strobing does not cancel out.
            if sign != last and (near == sign).any(0).mean() - (near == -sign).any(0).mean() >= 0.25:
                together[i] = last = sign
                break
    ahead = lambda v: np.array([v[i:i + fps].sum(0) for i in range(n)])  # noqa: E731
    strobe = ahead(together != 0) > 6
    busy = (ahead(swings != 0) > 6).mean(1) >= 0.25
    return _spread(strobe, fps), _spread(busy & ~strobe, fps)


def shimmer(renderer: Renderer, n: int) -> float:
    """How much fine texture boils between two frames, beyond what motion explains."""
    a, b = (cv2.cvtColor(renderer.frame(k), cv2.COLOR_RGB2GRAY) for k in (n, n + 1))
    flow = cv2.calcOpticalFlowFarneback(a, b, None, 0.5, 4, 21, 3, 7, 1.5, 0)
    y, x = np.mgrid[:a.shape[0], :a.shape[1]].astype("f4")
    back = cv2.remap(b, x + flow[..., 0], y + flow[..., 1], cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    a, back = a.astype("f4"), back.astype("f4")
    fine = lambda v: v - cv2.GaussianBlur(v, (0, 0), 2.5)  # noqa: E731
    return float(np.abs(fine(a) - fine(back)).mean() / (np.abs(fine(a)).mean() + 1.0))


def missed(changes: dict, cut: Cut, lo: float, hi: float) -> list[int]:
    """Big musical moments where the picture does not change shot."""
    strong = sorted({k for picks in changes.values() for k, size in picks if size >= 0.8 and k % 4 == 0 and lo + 4 < k < hi - 4})
    return [k for k in strong if min(abs(s.beat - k) for s in cut.shots) > 1]


def review(project: Project, cut: Cut, analysis: dict, axes: dict) -> tuple[list[Finding], dict]:
    song: Song = project.song
    first, count = cut.frame_range(song)
    lo, hi = song.beat(first / song.fps), song.beat((first + count) / song.fps)
    cells, tiny = watch(project, cut)
    at = lambda i: f"{i / song.fps:.1f} s"  # noqa: E731
    out: list[Finding] = []
    say = lambda level, text: out.append(Finding(level, text))  # noqa: E731

    # Safety and technique
    flashing, busy = flashes(cells, song.fps)
    if busy:
        say("look", "bold shapes pass so fast that a large area flickers at " + ", ".join(f"{t:.1f} s" for t in busy[:6])
            + "; slow the movement or lower its contrast")
    if flashing:
        say("fix", "flashes too fast to be safe for photosensitive viewers at " + ", ".join(f"{t:.1f} s" for t in flashing[:6]))
    light = cells.mean((1, 2)) ** (1 / 2.2)
    dark = np.where(light < 0.02)[0]
    middle = dark[(dark > 2 * song.fps) & (dark < count - 3 * song.fps)]
    if len(middle) > song.fps / 2:
        say("fix", f"the picture is black around {at(middle[0])}")
    change = np.abs(np.diff(tiny.astype("i2"), axis=0)).mean((1, 2, 3))
    still_for, best, where = 0, 0, 0
    for i, c in enumerate(change):
        still_for = still_for + 1 if c < 0.25 else 0
        if still_for > best:
            best, where = still_for, i
    if best > 2.5 * song.fps:
        say("fix", f"nothing moves for {best / song.fps:.1f} s, ending at {at(where)}")
    contrast = [float(np.percentile(f, 97) - np.percentile(f, 3)) / 255 for f in tiny[::song.fps]]
    weak = [i for i, c in enumerate(contrast) if c < 0.45 and 2 <= i <= len(contrast) - 4]
    if len(weak) > 2:
        say("look", f"weak contrast in {len(weak)} s of the video, first at {weak[0]} s; the covers have solid blacks and clean lights")

    renderer = Renderer(project.look(cut), project.features)
    boiling = []
    inside = [s for s in cut.shots if s.end > lo and s.beat < hi]
    for s in inside:
        n = song.frame((max(s.beat, lo) + min(s.end, hi)) / 2)
        if renderer.look.hold > 1:
            continue  # texture that changes with each held drawing is the point
        value = shimmer(renderer, n)
        if value > 0.75:
            boiling.append((value, s))
    if boiling:
        names = ", ".join(f"{s.scene} at beat {s.beat:g}" for _, s in sorted(boiling, key=lambda b: -b[0])[:5])
        say("look", f"fine texture may shimmer in {names}; check with a full-size preview")

    # Editing
    gone = missed(analysis["changes"], cut, lo, hi)
    if gone:
        say("look", "big musical changes without a new shot at beats " + ", ".join(map(str, gone)))
    lengths = np.array([min(s.end, hi) - max(s.beat, lo) for s in inside])
    if len(lengths) >= 6 and len(set(lengths.round(1))) == 1:
        say("look", f"every shot lasts {lengths[0]:g} beats; vary the pace with the energy of the song")
    off = [s.beat for s in inside if abs(s.beat - round(s.beat)) > 0.02]
    if off:
        say("look", "shots that do not start on a beat: " + ", ".join(f"{b:g}" for b in off[:6]))
    scenes = {s.scene for s in inside}
    if count / song.fps > 90 and len(scenes) < 4:
        say("look", f"only {len(scenes)} scenes in a full song; it may feel long")
    opening = tiny[min(song.fps, count - 1)]
    if opening.std() < 18 and cut.start is not None:
        say("look", "the first second is almost empty; a Reel is judged on it")

    # Identity
    try:
        picture = cv2.imread(str(project.input("cover")))
        x, y, w, h = cover.layout(picture).art
        picture = picture[y:y + h, x:x + w]
    except ValueError:
        pass
    wanted = _lab([c for c, _ in cover.inks(picture, 10)])
    sample = [f[..., ::-1] for f in tiny[:: max(1, len(tiny) // 40)]]
    used = cover.inks(np.vstack([cv2.resize(f, (96, 96)) for f in sample]), 8)
    stray = [c for c, share in used if share > 0.04 and np.linalg.norm(wanted - _lab([c]), axis=1).min() > 38]
    if stray:
        say("look", "colours far from the cover: " + ", ".join("#" + c for c in stray))

    sign = looks.signature(list(tiny[:: max(1, len(tiny) // 48)]))
    others = [e for e in looks.load() if e["name"] != project.slug]
    near = sorted(((looks.distance(sign, e["signature"]), e) for e in others), key=lambda d: d[0])
    if near:
        d, e = near[0]
        if d < looks.TOO_CLOSE:
            say("fix", f"looks too much like {e['title']} (difference {d:.2f}, needs {looks.TOO_CLOSE:.2f})")
        elif d < looks.NEAR:
            say("look", f"nearest to {e['title']} (difference {d:.2f}); make sure they do not feel like a pair")
        else:
            say("good", f"clearly different from earlier videos; the nearest is {e['title']} (difference {d:.2f})")
    shared = [(e["title"], [k for k in looks.AXES if axes.get(k) == e["axes"].get(k)]) for e in others if e.get("axes")]
    for name, same in shared:
        if len(same) >= 4:
            say("fix", f"makes the same choices as {name}: {', '.join(same)}")
    if not any(f.level != "good" for f in out):
        say("good", "no technical problems found")
    return out, sign


def _lab(colours: list[str]) -> np.ndarray:
    a = np.array([[int(c[i:i + 2], 16) / 255 for i in (0, 2, 4)] for c in colours], "f4")[None]
    return cv2.cvtColor(a, cv2.COLOR_RGB2LAB)[0]


def safe_zones(picture: np.ndarray) -> np.ndarray:
    """A vertical BGR frame with the parts Instagram covers (header, caption, buttons) shaded."""
    h, w = picture.shape[:2]
    out = picture.copy()
    for part in (np.s_[:int(0.14 * h)], np.s_[int(0.80 * h):], np.s_[int(0.55 * h):int(0.80 * h), int(0.86 * w):]):
        out[part] = (out[part] * 0.45 + np.array([60, 40, 200]) * 0.55).astype(np.uint8)
    return out

"""Love Like This: the cover's synth city, rebuilt in layers and moving to the song."""
import math

import cv2
import numpy as np

from trackvideo import Cut, Look, Shot, ease

INKS = ["17121a", "f2ead9", "ef7350", "16a3a6", "a8cf38", "2a5fb0", "d23690", "5a2a86"]  # ink, paper, six colours
PALETTE = [tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)) for h in INKS]
COVER_ZOOM = 0.42  # vertical cut: zoom at which the painting sits in its square window


def S(beat, scene, p=(0, 0, 0, 0), c0=(0, 0, 1, 0), c1=None, tr=0, td=1.0, **data):
    return Shot(beat, scene, p=p, transition=tr, transition_beats=td, data=dict(c0=c0, c1=c1 or c0, **data))


def cover_camera(beat):
    """Vertical cut: open on the cover, fall into it, and come back out at the end."""
    if beat < 320:
        x = (beat - 314) / 6
        e = ease(x) * 0.9 + 0.1 * min(max(x, 0), 1)
        z = COVER_ZOOM * (1.75 / COVER_ZOOM) ** e
        m = min(1, (z / COVER_ZOOM - 1) / (1.75 / COVER_ZOOM - 1) * 1.6)
        return [0.0, 0.09 + 0.03 * m, z, 0.0]
    return [0.0, 0.09, COVER_ZOOM * (1.5 / COVER_ZOOM) ** (1 - ease((beat - 368) / 5)), 0.0]


class LOOK(Look):
    def __init__(self, *args):
        super().__init__(*args)
        self.post = self.read("post_vertical" if self.vertical else "post")

    def read(self, name):
        return (self.root / "scenes" / f"{name}.glsl").read_text()

    def scene(self, name):
        return self.read("common") + self.read(name) + "\nO=vec4(col,1);}"

    def load(self, r):
        r.image("tCity", cv2.imread(str(self.layers / "city.png"), -1))
        r.image("tCov", cv2.imread(str(self.layers / "painting.png")))
        r.image("tPap", paper())
        r.image("tTxt", self.lettering())

    def lettering(self):
        a, b = (cv2.imread(str(self.layers / f"{n}.png"), 0) for n in ("artist", "title"))
        w, h = self.cut.width, self.cut.height
        page = np.zeros((h, w), np.uint8)
        if self.vertical:
            half = 475
            left, right = w // 2 - half - 2, w // 2 + half + 2
            top, bottom = h // 2 - half - 24 - a.shape[0], h // 2 + half + 26
        else:
            left, right = int(960 - 1920 * 0.44) - 8, int(960 + 1920 * 0.44) + 15
            y = (540 - 540 * 0.729 - 74) / 2 + 1
            top, bottom = int(y), int(1080 - y - b.shape[0] + 2)
        page[top:top + a.shape[0], left:left + a.shape[1]] = a
        page[bottom:bottom + b.shape[0], right - b.shape[1]:right] = b
        return page

    def camera(self, f):
        d, k = f.shot.data, f.kick
        if d.get("cover"):
            return cover_camera(f.beat)
        x = min(max((f.beat - f.shot.beat) / (f.shot.end - f.shot.beat), 0), 1.15)
        s = 0.65 * x + 0.35 * (x * x * (3 - 2 * x) if x < 1 else 1)
        a, b = np.array(d["c0"], float), np.array(d["c1"], float)
        c = a + (b - a) * s
        c[2] = a[2] * (b[2] / a[2]) ** s * (1 + 0.012 * k)
        return c.tolist()

    def uniforms(self, f):
        d = f.shot.data
        a, b = (0, 0, cover_camera(f.beat)[2]), (0, 0, cover_camera(f.beat)[2])
        if not d.get("cover"):
            a, b = d["c0"], d["c1"]
        # Print dots grow in powers of two with the zoom, so they never shimmer.
        return dict(uS=2.0 ** round(math.log2(max(1, math.sqrt(a[2] * b[2])) * 0.85)), C=PALETTE)

    def post_uniforms(self, f):
        if self.vertical:
            window = (9, 9)
            if f.shot.data.get("cover"):
                half = 0.495 * cover_camera(f.beat)[2] / COVER_ZOOM
                window = (half if half < 0.5625 else 9, half if half < 1 else 9)
            return dict(uFade=1.0, uWin=window)
        # The printed cover frame opens at the start and closes at the end.
        frame = 1 - ease((f.beat - 6) / 9) if f.beat < 100 else ease((f.beat - 492) / 11)
        return dict(uFrame=frame, uTxt=1.0, uFade=min(1, f.t / 0.6) * min(1, max(0, (f.song.duration - f.t - 0.05) / 1.2)))


def paper():
    """Fine paper tooth, plus a few printed specks in the last channel."""
    rng = np.random.default_rng(3)
    specks = np.zeros((1080, 1920), np.uint8)
    for _ in range(420):
        x, y = rng.integers(0, 1920), rng.integers(0, 1080)
        size = (int(rng.integers(1, 5)), int(rng.integers(1, 4)))
        cv2.ellipse(specks, (int(x), int(y)), size, float(rng.integers(0, 180)), 0, 360, 255, -1, cv2.LINE_AA)
    n = cv2.GaussianBlur(rng.normal(0, 1, (1080, 1920)), (0, 0), 0.8)
    n = np.clip(n / n.std() * 42 + 128, 0, 255).astype(np.uint8)
    return np.dstack([n, n, specks])


C = (1, 0, 0, 0)
FULL = [
    S(-9, "city", (1, 0, 0, 0), (0, 0, 1, 0), (0, 0, 1.1, 0)),
    S(16, "city", (1, 0, 0, 0), (-0.45, -0.05, 2.6, 0.05), (0, -0.1, 2.4, -0.03), tr=3),
    S(24, "city", (1, 0, 0, 0), (0.02, 0.45, 2.2, 0), (0.02, 0.1, 1.9, 0)),
    S(32, "keys", (0, 0, 0, 0), (0, 0, 1, 0), (0, 0.05, 1.08, 0), tr=3),
    S(48, "river", (0.15, 0.45, 0.75, 1), (0, 0, 1.1, 0), (0, 0, 0.9, 0.12), tr=3),
    S(60, "heart", (0, 0, 0, 1), (0, -0.02, 1.6, 0), (0, -0.02, 1.1, 0)),
    S(64, "city", (1, 0, 0, 0), (0, 0, 1.28, 0), (0, 0, 1, 0), tr=2),
    S(72, "heart", (0.5, 0, 0, 1), (0, 0, 1, 0), (0, 0, 1.12, 0)),
    S(80, "city", (1, 0, 0, 0), (-0.42, -0.6, 3.3, 0), (-0.1, -0.58, 3, 0)),
    S(88, "vinyl", (12, 1, 0, 0), (0, 0, 1.05, 0), (0, 0, 0.95, 0)),
    S(96, "terrain", (1, 0, 0, 0), (0, 0, 1, 0), (0, 0.05, 1.08, 0), tr=1),
    S(112, "river", (-0.25, 0.6, 0.7, 1.1), (-0.3, 0, 1, 0), (0.3, 0, 1, 0)),
    S(120, "city", (1, 0, 0, 0), (-0.07, 0.28, 3.2, 0), (-0.07, 0.26, 2.4, 0)),
    S(128, "kaleido", (8, 1, 0, 1), (0, 0, 1.15, 0), (0, 0, 0.9, 0), tr=2),
    S(136, "keys", (0, 0, 0, 0), (-0.25, -0.1, 1.35, -0.04), (0.25, -0.1, 1.35, 0.04)),
    S(144, "city", (1, 0, 0, 0), (-0.35, 0.05, 1.35, 0.02), (0.35, 0.05, 1.35, -0.02)),
    S(152, "heart", (0.75, 1, 1, 1), (0, 0, 0.9, 0), (0, 0, 1.05, 0)),
    S(160, "vinyl", (12, -1, 1, 0), (0.35, 0, 1.1, 0), (-0.35, 0, 1.1, 0), tr=1),
    S(168, "river", (1.1, 0.3, 0.6, 1.2), (0, 0, 0.95, 0), (0, 0, 1.1, -0.2)),
    S(176, "city", (1, 0, 0, 0), (0.45, -0.5, 2.6, -0.03), (0.35, -0.05, 2.3, 0.03)),
    S(184, "heart", (0, 0, 0, 1), (0, 0, 2.2, 0), (0, 0, 1.3, 0)),
    S(192, "city", (1, 0, 0, 0), (0, -0.05, 1.2, 0), (0, 0.02, 1.02, 0), tr=2),
    S(200, "terrain", (1, 1, 0, 0), (-0.15, 0, 1.05, 0), (0.15, 0.04, 1.05, 0)),
    S(208, "kaleido", (12, 1.2, 2, 1), (0, 0, 1, 0), (0, 0, 1.2, 0)),
    S(216, "city", (1, 0, 0, 0), (-0.42, -0.6, 3.3, 0), (-0.1, -0.58, 3, 0)),
    S(220, "city", (1, 0, 0, 0), (-0.45, -0.05, 2.6, 0.05), (0, -0.1, 2.4, -0.03)),
    S(224, "vinyl", (18, 1, 0, 0), (0, 0, 0.9, 0), (0, 0, 1.2, 0.1)),
    S(232, "heart", (0.75, 0, 1, 1), (0, 0, 1.1, 0), (0, 0, 0.95, 0)),
    S(240, "river", (0.1, 0.25, 0.8, 0.8), (0, 0, 0.85, 0), (0, 0.1, 1.05, 0), tr=3),
    S(256, "keys", (0, 0, 0, 0), (0, 0.12, 1.12, 0), (0, 0, 1, 0), tr=3),
    S(272, "city", (1, 0, 0, 0), (0, 0.35, 1.7, 0), (0, 0, 1.05, 0), tr=3),
    S(288, "terrain", (0.8, 0, 0, 0), (0, 0.12, 1.15, 0), (0, 0, 1, 0), tr=3),
    S(304, "heart", (0, 1, 0, 1), (0, -0.03, 3, 0), (0, -0.02, 1.2, 0), tr=3),
    S(320, "city", (1, 0, 0, 0), (0, 0, 1.3, 0), (0, 0, 1, 0), tr=2),
    S(328, "heart", (0.75, 0, 1, 1), (0, 0, 1, 0), (0, 0, 1.15, 0)),
    S(336, "river", (-0.6, 0.8, 0.5, 1.15), (0, 0, 1.1, 0), (0, 0, 0.95, 0.2)),
    S(344, "vinyl", (12, 1, 1, 0), (-0.4, 0.1, 1.3, 0), (0.4, -0.1, 1.3, 0)),
    S(352, "city", (1, 0, 0, 0), (0.45, -0.5, 2.6, -0.03), (0.35, -0.05, 2.3, 0.03), tr=1),
    S(356, "city", (1, 0, 0, 0), (-0.07, 0.28, 3.2, 0), (-0.07, 0.26, 2.4, 0)),
    S(360, "kaleido", (6, 1, 4, 1), (0, 0, 1.2, 0), (0, 0, 0.9, 0)),
    S(368, "keys", (0, 0, 0, 0), (0.3, -0.1, 1.4, 0.05), (-0.3, -0.1, 1.3, -0.05)),
    S(376, "heart", (0, 0, 0, 1), (0, 0, 1, 0), (0, 0, 2.4, 0)),
    S(384, "terrain", (1.15, 1, 0, 0), (0, 0, 1, 0), (0, 0.05, 1.1, 0), tr=2),
    S(392, "city", (1, 0, 0, 0), (0.4, 0, 1.35, -0.03), (-0.3, 0.05, 1.25, 0.03)),
    S(400, "river", (0, 0.7, 0.6, 1.3), (0, 0, 1, 0), (0, 0, 1.15, 0.25)),
    S(408, "heart", (1, 1, 1, 1), (0, 0, 0.85, 0), (0, 0, 1.1, 0)),
    S(416, "vinyl", (18, -1, 0, 0), (0, 0, 1.3, 0), (0, 0, 0.95, 0), tr=1),
    S(424, "kaleido", (10, 1, 1, 1), (0, 0, 0.95, 0), (0, 0, 1.25, 0)),
    S(432, "city", (1, 0, 0, 0), (0.02, 0.45, 2.2, 0), (0.02, 0.1, 1.9, 0), tr=3),
    S(448, "river", (0.2, 0.3, 0.9, 0.8), (0, 0, 1.05, 0), (0, 0, 0.9, 0), tr=3),
    S(464, "keys", (0, 0, 0, 0), (0, 0, 1.05, 0), (0, 0.08, 1, 0), tr=3),
    S(480, "heart", (-0.25, 0, 0, 1), (0, 0, 1.5, 0), (0, 0, 0.95, 0), tr=3),
    S(488, "city", (1, 0, 0, 0), (0, 0, 1.1, 0), (0, 0, 1, 0), tr=3),
]
# About 32 seconds around the last drop, recomposed for a phone rather than cropped.
VERTICAL = [
    S(312, "city", C, cover=True),
    S(320, "heart", (0.75, 0, 1, 1), (0, 0.06, 0.80, 0), (0, 0.06, 0.68, 0), tr=2, td=0.5),
    S(328, "vinyl", (12, 1, 0, 0), (0, 0, 0.60, 0), (0, 0, 0.68, 0.1)),
    S(336, "river", (1.25, 0.35, 0.55, 1.0), (0, 0, 0.95, 0), (0, 0, 0.85, 0.15), tr=1, td=0.5),
    S(344, "keys", (0, 0, 0, 0), (-0.45, 0.02, 0.95, 0), (0.45, 0.02, 0.95, 0)),
    S(352, "city", C, (0.42, -0.50, 2.0, -0.03), (0.35, -0.15, 1.8, 0.03), tr=1, td=0.5),
    S(356, "city", C, (-0.07, 0.30, 2.6, 0), (-0.07, 0.26, 1.9, 0)),
    S(360, "kaleido", (8, 1, 4, 1), (0, 0, 0.85, 0), (0, 0, 0.70, 0)),
    S(364, "terrain", (1, 1, 0, 0), (0, 0.10, 0.80, 0), (0, 0.14, 0.86, 0)),
    S(368, "city", C, tr=2, td=0.6, cover=True),
]
CUTS = [
    Cut("full", 1920, 1080, FULL, supersample=1, label="full video, 1080p"),
    Cut("reel", 1080, 1920, VERTICAL, start=312, end=378, audio_fade_in=0.04, audio_fade_out=1.6, label="Reels and Stories"),
]

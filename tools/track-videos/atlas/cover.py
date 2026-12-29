"""Taking an Atlas Irwin cover apart: its frame, lettering, inks, and clean enlarged artwork."""
from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np


@dataclass
class Layout:
    paper: tuple[int, int, int]  # BGR
    art: tuple[int, int, int, int]  # x, y, width, height of the illustration, frame included
    artist: np.ndarray  # lettering as alpha masks
    title: np.ndarray


def layout(image: np.ndarray) -> Layout:
    """The house layout: speckled paper, name top left, framed art, title bottom right."""
    h, w = image.shape[:2]
    k = 700 / w
    small = cv2.resize(image, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
    edge = np.concatenate([small[:, :8].reshape(-1, 3), small[:, -8:].reshape(-1, 3)])
    paper = np.median(edge, 0)
    away = (np.abs(small.astype(float) - paper).max(2) > 40).astype(np.uint8)
    # Lines of lettering are thin bands of rows; the art fills most of its rows.
    rows = np.where(away.mean(1) > 0.45)[0]
    columns = np.where(away.mean(0) > 0.45)[0]
    if len(rows) < 0.4 * len(small) or len(columns) < 0.4 * len(small):
        raise ValueError("this cover does not use the framed layout; take it apart by hand in prepare.py")
    x, y = int(columns[0] / k), int(rows[0] / k)
    x1, y1 = int((columns[-1] + 1) / k), int((rows[-1] + 1) / k)
    gap = max(2, round(0.004 * h))
    return Layout(tuple(int(v) for v in paper), (x, y, x1 - x, y1 - y),
                  _lettering(image[:max(y - gap, 1)], paper), _lettering(image[y1 + gap:], paper))


def _lettering(band: np.ndarray, paper: np.ndarray) -> np.ndarray:
    grey, light = cv2.cvtColor(band, cv2.COLOR_BGR2GRAY), float(paper.mean())
    dark = (grey < light * 0.45).astype(np.uint8)
    n, labels, stats, _ = cv2.connectedComponentsWithStats(dark)
    tall = max((stats[i][3] for i in range(1, n)), default=0)
    letters = [i for i in range(1, n) if stats[i][3] > 0.6 * tall and tall > 0.2 * len(band)]
    if not letters:
        return np.zeros((1, 1), np.uint8)
    x, y = (min(stats[i][j] for i in letters) for j in (0, 1))
    x1, y1 = (max(stats[i][j] + stats[i][j + 2] for i in letters) for j in (0, 1))
    pad = 3
    part = np.s_[max(y - pad, 0):y1 + pad, max(x - pad, 0):x1 + pad]
    keep = cv2.dilate(np.isin(labels[part], letters).astype(np.uint8), np.ones((5, 5)))
    return (np.clip((light * 0.75 - grey[part].astype(float)) / (light * 0.55), 0, 1) * keep * 255).astype(np.uint8)


def inks(image: np.ndarray, count: int = 8) -> list[tuple[str, float]]:
    """The cover's main colours as (hex, share), most used first. Close shades are merged."""
    small = cv2.resize(image, (200, 200), interpolation=cv2.INTER_AREA)
    lab = cv2.cvtColor(small.astype("f4") / 255, cv2.COLOR_BGR2LAB).reshape(-1, 3)
    cv2.setRNGSeed(1)
    stop = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 60, 0.2)
    _, label, centre = cv2.kmeans(lab, 24, None, stop, 3, cv2.KMEANS_PP_CENTERS)
    share = np.bincount(label.ravel(), minlength=24) / len(lab)
    # Averages look muddy; use the more saturated side of each group, which is the ink itself.
    colour = []
    for i in range(24):
        group = lab[label.ravel() == i]
        chroma = np.hypot(group[:, 1], group[:, 2])
        colour.append(np.median(group[chroma >= np.quantile(chroma, 0.6)], 0) if len(group) else centre[i])
    # Rank saturated accents above dull mixtures so that small, important inks survive.
    weight = [s * (1 + np.hypot(c[1], c[2]) / 25) for s, c in zip(share, colour)]
    out: list[list] = []
    for i in np.argsort(weight)[::-1]:
        near = next((o for o in out if np.linalg.norm(o[0] - colour[i]) < 24), None)
        if near:
            near[1] += share[i]
        elif len(out) < count:
            out.append([colour[i], share[i]])
    result = []
    for c, s in sorted(out, key=lambda o: -o[1]):
        b, g, r = (cv2.cvtColor(c.reshape(1, 1, 3).astype("f4"), cv2.COLOR_LAB2BGR)[0, 0] * 255).round().clip(0, 255)
        result.append((f"{int(r):02x}{int(g):02x}{int(b):02x}", round(float(s), 3)))
    return result


def enlarge(image: np.ndarray, factor: int = 4, steps: int = 14) -> np.ndarray:
    """Clean enlargement for close-ups. Sharpens contours and dots that are there; invents nothing."""
    a = cv2.resize(image.astype("f4") / 255, None, fx=factor, fy=factor, interpolation=cv2.INTER_CUBIC)
    a = cv2.GaussianBlur(a, (0, 0), 1.2)
    k = np.ones((3, 3), np.uint8)
    for _ in range(steps):
        g = cv2.GaussianBlur(cv2.cvtColor(a, cv2.COLOR_BGR2GRAY), (0, 0), 2.2)
        gx, gy = cv2.Sobel(g, cv2.CV_32F, 1, 0), cv2.Sobel(g, cv2.CV_32F, 0, 1)
        xx, yy = cv2.Sobel(g, cv2.CV_32F, 2, 0), cv2.Sobel(g, cv2.CV_32F, 0, 2)
        xy = cv2.Sobel(g, cv2.CV_32F, 1, 1)
        across = (gx * gx * xx + 2 * gx * gy * xy + gy * gy * yy) / (gx * gx + gy * gy + 1e-6)
        s = np.tanh(across * 60)[..., None]
        a = a + 0.28 * (np.maximum(-s, 0) * (cv2.dilate(a, k) - a) - np.maximum(s, 0) * (a - cv2.erode(a, k)))
    return np.clip(cv2.GaussianBlur(a, (0, 0), 0.7) * 255, 0, 255).astype(np.uint8)


def cut_out(image: np.ndarray, outline: list[tuple[float, float]], reach: int = 12, soft: float = 1.2) -> np.ndarray:
    """BGRA cut-out. Trace roughly; the edge then snaps to the drawing within `reach` pixels."""
    rough = np.zeros(image.shape[:2], np.uint8)
    cv2.fillPoly(rough, [np.array(outline).round().astype(np.int32)], 1)
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * reach + 1,) * 2)
    sure, outside = cv2.erode(rough, k), 1 - cv2.dilate(rough, k)
    state = np.where(rough > 0, cv2.GC_PR_FGD, cv2.GC_PR_BGD).astype(np.uint8)
    state[sure > 0], state[outside > 0] = cv2.GC_FGD, cv2.GC_BGD
    cv2.grabCut(image, state, None, np.zeros((1, 65)), np.zeros((1, 65)), 4, cv2.GC_INIT_WITH_MASK)
    mask = np.isin(state, (cv2.GC_FGD, cv2.GC_PR_FGD)).astype(np.uint8)
    mask = cv2.morphologyEx(cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((5, 5))), cv2.MORPH_CLOSE, np.ones((7, 7)))
    n, labels, stats, _ = cv2.connectedComponentsWithStats(mask)
    if n > 1:
        mask = (labels == 1 + stats[1:, cv2.CC_STAT_AREA].argmax()).astype(np.uint8)
    return np.dstack([image, cv2.GaussianBlur(mask * 255, (0, 0), soft)])


def distance_field(mask: np.ndarray, reach: float = 32) -> np.ndarray:
    """8-bit distance field (128 on the edge, brighter inside), so a silhouette stays crisp at any zoom."""
    inside = (mask > 127).astype(np.uint8)
    d = cv2.distanceTransform(inside, cv2.DIST_L2, 5) - cv2.distanceTransform(1 - inside, cv2.DIST_L2, 5)
    return np.clip(128 + d * 127 / reach, 0, 255).astype(np.uint8)


def travel(cost: np.ndarray, start: tuple[float, float]) -> np.ndarray:
    """Cheapest path from start (x, y in cells) to everywhere. For ink that spreads along a drawing."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import dijkstra

    h, w = cost.shape
    index = np.arange(h * w).reshape(h, w)
    rows, cols, price = [], [], []
    for dy, dx in ((0, 1), (1, 0), (1, 1), (1, -1), (1, 2), (2, 1), (1, -2), (2, -1)):
        ys, xs = slice(0, h - dy), slice(max(0, -dx), w - max(0, dx))
        yt, xt = slice(dy, h), slice(max(0, dx), w + min(0, dx))
        rows.append(index[ys, xs].ravel())
        cols.append(index[yt, xt].ravel())
        price.append((np.hypot(dx, dy) * (cost[ys, xs] + cost[yt, xt]) / 2).ravel())
    graph = coo_matrix((np.concatenate(price), (np.concatenate(rows), np.concatenate(cols))), (h * w, h * w)).tocsr()
    x, y = (int(round(np.clip(v, 0, m - 1))) for v, m in zip(start, (w, h)))
    return dijkstra(graph, directed=False, indices=index[y, x]).reshape(h, w).astype("f4")

"""Bring a figure on a cover to life: joints, cloth and hair that move, without cutting the drawing apart.

The drawing becomes an elastic sheet. Trace rough areas for the parts that turn (head, upper arm, forearm, hand), the
strands that flow (hair, ribbons) and the things that must hold still. Everything between them stretches smoothly, so
there are no seams to hide. Coordinates are fractions of the picture, x to the right and y down.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import cv2
import numpy as np

Point = tuple[float, float]


@dataclass
class Part:
    name: str
    outline: list[Point]
    pivot: Point
    parent: str | None = None
    depth: float = 0.0  # above 0 is nearer than the sheet, below is further away


@dataclass
class Strand:
    """Hair, cloth or a ribbon. Waves run from the anchor, where it is attached, to the loose end."""

    name: str
    outline: list[Point]
    anchor: Point
    width: float = 0.02  # how far it swings at the loose end
    length: float = 0.35  # of one wave
    parent: str | None = None  # the part it grows from; its root moves with that part
    depth: float = 0.0


@dataclass
class Still:
    outline: list[Point]
    depth: float = 0.0


@dataclass
class Puppet:
    size: tuple[int, int]  # of the picture, width and height
    parts: list[Part]
    strands: list[Strand] = field(default_factory=list)
    stills: list[Still] = field(default_factory=list)
    cells: int = 150
    #: hold the border of the picture in place
    pinned_edge: bool = True

    def __post_init__(self) -> None:
        w, h = self.size
        self.nx = self.cells + 1
        self.ny = max(3, round(self.cells * h / w)) + 1
        self.aspect = h / w
        gx, gy = np.meshgrid(np.linspace(0, 1, self.nx), np.linspace(0, 1, self.ny))
        self.uv = np.stack([gx, gy], -1)
        self._rest = self.uv * [1, self.aspect]  # equal units both ways, so turning does not shear
        i = np.arange(self.nx * self.ny).reshape(self.ny, self.nx)
        a, b, c, d = i[:-1, :-1], i[:-1, 1:], i[1:, :-1], i[1:, 1:]
        self.faces = np.stack([a, b, c, b, d, c], -1).reshape(-1, 3).astype("i4")

        areas = [self._area(p.outline) for p in (*self.parts, *self.strands, *self.stills)]
        fixed = np.full((self.ny, self.nx), -1)
        for k in range(len(areas) - 1, -1, -1):  # parts win over strands, strands over stills
            fixed[areas[k]] = k
        still = len(self.parts) + len(self.strands)
        if self.pinned_edge:
            edge = np.zeros_like(fixed, bool)
            edge[[0, -1]], edge[:, [0, -1]] = True, True
            loose = np.isin(fixed, range(len(self.parts), still))
            fixed[edge & ~loose] = still + len(self.stills)
        count = still + len(self.stills) + 1
        # Areas are eased into each other over a few cells: a crease in the weights is a crease in the drawing.
        share = soften(self._harmonic(fixed, count), self.cells / 60)
        self.weights = share[..., : len(self.parts)].copy()
        self._swing = share[..., len(self.parts):still]
        depth = np.array([x.depth for x in (*self.parts, *self.strands, *self.stills)] + [0.0])
        self.depth = share @ depth
        rim = np.minimum(np.minimum(gx, 1 - gx), np.minimum(gy, 1 - gy) * self.aspect)
        calm = np.clip(rim / 0.10, 0, 1) if self.pinned_edge else np.ones_like(rim)
        self._swing = self._swing * (calm * calm * (3 - 2 * calm))[..., None]
        self._along, self._across = [], []
        for k, s in enumerate(self.strands):
            inside = fixed == len(self.parts) + k
            along = self._distance(inside, s.anchor)
            # Only the strand itself knows its direction; carry it outwards so that the surroundings follow calmly.
            near = soften(inside.astype("f4")[..., None], self.cells / 25)[..., 0] + 1e-4
            along = soften((np.where(inside, along, 0))[..., None], self.cells / 25)[..., 0] / near
            dy, dx = np.gradient(soften(along[..., None], self.cells / 40)[..., 0])
            across = soften(np.stack([-dy, dx], -1) * near[..., None], self.cells / 18)
            self._along.append(along)
            if s.parent:
                grip = share[..., len(self.parts) + k] * np.exp(-((along / 0.22) ** 2))
                self.weights[..., [p.name for p in self.parts].index(s.parent)] += grip
            self._across.append(across / (np.linalg.norm(across, axis=-1, keepdims=True) + 1e-6))

    # -- building ---------------------------------------------------------------------------------
    def _area(self, outline: list[Point]) -> np.ndarray:
        m = np.zeros((self.ny, self.nx), np.uint8)
        cv2.fillPoly(m, [np.round(np.array(outline) * [self.nx - 1, self.ny - 1]).astype(np.int32)], 1)
        return m > 0

    def _harmonic(self, fixed: np.ndarray, count: int) -> np.ndarray:
        """Every loose point takes the average of its neighbours: the shape a rubber sheet settles into."""
        from scipy.sparse import coo_matrix
        from scipy.sparse.linalg import splu

        n = fixed.size
        index = np.arange(n).reshape(fixed.shape)
        pairs = np.concatenate([np.stack([index[:, :-1], index[:, 1:]], -1).reshape(-1, 2),
                                np.stack([index[:-1], index[1:]], -1).reshape(-1, 2)])
        i, j = np.concatenate([pairs, pairs[:, ::-1]]).T
        near = coo_matrix((np.ones(len(i)), (i, j)), (n, n)).tocsr()
        flat = fixed.ravel()
        free, held = np.where(flat < 0)[0], np.where(flat >= 0)[0]
        if not len(held):
            raise ValueError("a puppet needs at least one part, strand or still area")
        out = np.zeros((n, count))
        out[held, flat[held]] = 1
        if len(free):
            degree = coo_matrix((np.asarray(near.sum(1)).ravel()[free], (range(len(free)),) * 2)).tocsc()
            out[free] = splu((degree - near[free][:, free]).tocsc()).solve(near[free][:, held] @ out[held])
        return out.reshape(*fixed.shape, count)

    def _distance(self, area: np.ndarray, anchor: Point) -> np.ndarray:
        """Distance from the anchor measured along the strand, in picture widths."""
        start = np.array([anchor[0] * (self.nx - 1), anchor[1] * (self.ny - 1)])
        return travel(np.where(area, 1.0, 12.0), start) / (self.nx - 1)

    # -- moving -----------------------------------------------------------------------------------
    def pose(self, turns: dict[str, float | tuple[float, float, float]], seconds: float = 0.0, swing: float = 1.0,
             speed: float = 1.0, view: tuple[float, float] = (0, 0)) -> np.ndarray:
        """Where every point of the sheet goes, as fractions of the picture.

        turns: degrees for each part (positive is clockwise), or (degrees, dx, dy) to shift it as well. A part carries
        its children. swing scales the waves in the strands and speed sets how many run past in a second. view slides
        near and far things apart, for a camera that moves around the picture instead of over it.
        """
        unknown = set(turns) - {p.name for p in self.parts}
        if unknown:
            raise KeyError(f"no such part: {', '.join(sorted(unknown))}")
        world: dict[str, np.ndarray] = {}
        out = self._rest.copy()
        for k, p in enumerate(self.parts):
            degrees, dx, dy = (*np.atleast_1d(turns.get(p.name, 0.0)), 0.0, 0.0)[:3]
            c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
            x, y = p.pivot[0], p.pivot[1] * self.aspect
            local = np.array([[c, -s, x - c * x + s * y + dx], [s, c, y - s * x - c * y + dy], [0, 0, 1]])
            if p.parent and p.parent not in world:
                raise ValueError(f"list {p.parent!r} before its child {p.name!r}")
            world[p.name] = m = world[p.parent] @ local if p.parent else local
            out += self.weights[..., k:k + 1] * (self._rest @ m[:2, :2].T + m[:2, 2] - self._rest)
        for k, s in enumerate(self.strands):
            along = self._along[k]
            # Two waves of different length never line up, which is what stops cloth from looking like a sine.
            wave = np.sin(2 * np.pi * (along / s.length - seconds * speed)) \
                + 0.45 * np.sin(2 * np.pi * (along / (s.length * 0.57) - seconds * speed * 1.31) + 1.7)
            loose = self._swing[..., k] * np.clip(along / 0.25, 0, 1) ** 1.3
            out += (swing * s.width * loose * wave)[..., None] * self._across[k]
        out += np.asarray(view) * self.depth[..., None]
        return out / [1, self.aspect]

    def folded(self, posed: np.ndarray) -> float:
        """Share of the sheet that turned inside out. Anything above a trace shows as a tear; bend less there."""
        a, b, c = (posed.reshape(-1, 2)[self.faces[:, i]] for i in range(3))
        u, v = b - a, c - a
        return float((u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0] <= 0).mean())


def soften(field_: np.ndarray, sigma: float) -> np.ndarray:
    return np.dstack([cv2.GaussianBlur(field_[..., k], (0, 0), sigma, borderType=cv2.BORDER_REPLICATE)
                      for k in range(field_.shape[-1])])


def travel(cost: np.ndarray, start: Point) -> np.ndarray:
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
        price.append((math.hypot(dx, dy) * (cost[ys, xs] + cost[yt, xt]) / 2).ravel())
    graph = coo_matrix((np.concatenate(price), (np.concatenate(rows), np.concatenate(cols))), (h * w, h * w)).tocsr()
    x, y = (int(round(np.clip(v, 0, m - 1))) for v, m in zip(start, (w, h)))
    return dijkstra(graph, directed=False, indices=index[y, x]).reshape(h, w).astype("f4")

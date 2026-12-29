"""A project folder: song.json (facts), video.py (the look and the edit), optional prepare.py (cover layers)."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import sys
from functools import cached_property
from pathlib import Path

import numpy as np

from .look import Look
from .timeline import Cut, Song

ENGINE = Path(__file__).resolve().parent
LOOK_FILES = ("ink.py", "ink.glsl", "kit.py", "cover.py", "puppet.py", "motion.py")  # the parts of atlas/ that can change a pixel


def home() -> Path:
    return Path(os.environ.get("TRACKVIDEO_HOME", Path.home() / ".cache" / "trackvideo"))


class ProjectError(Exception):
    """Something the person running the tool can fix; shown without a traceback."""


class Project:
    def __init__(self, root: str | Path):
        self.root = Path(root).resolve()
        path = self.root / "song.json"
        if not path.is_file():
            raise ProjectError(f"{self.root} is not a video project (no song.json)")
        self.facts = json.loads(path.read_text("utf-8"))
        self.slug = self.root.name
        # Fast local disk, never the project folder: layers, analysis and rendered pieces are all rebuildable.
        tag = hashlib.sha1(str(self.root).encode()).hexdigest()[:6]
        self.build = home() / "build" / f"{self.slug}-{tag}"
        self.layers = self.build / "layers"

    def input(self, key: str) -> Path:
        value = self.facts.get(key)
        path = self.root / value if value else None
        if not path or not path.is_file():
            raise ProjectError(f"song.json needs {key!r} to point at a file; looked for {path or 'nothing'}")
        return path

    @property
    def wav(self) -> Path:
        return self.build / "song.wav"

    @property
    def features_path(self) -> Path:
        return self.build / "features.npz"

    @cached_property
    def features(self) -> dict[str, np.ndarray]:
        if not self.features_path.is_file():
            raise ProjectError(f"run `tv analyze {self.root}` first")
        with np.load(self.features_path) as z:
            return {k: z[k] for k in z.files}

    @cached_property
    def song(self) -> Song:
        f = self.facts
        if f.get("bpm") is None or f.get("beat0") is None:
            raise ProjectError("song.json needs bpm and beat0; `tv analyze` suggests them")
        warp = tuple(tuple(map(float, row)) for row in f["warp"]) if f.get("warp") else None
        return Song(f["title"], float(f["bpm"]), float(f["beat0"]), float(self.features["duration"]),
                    int(f.get("fps", 24)), f.get("artist", "Atlas Irwin"), warp)

    @cached_property
    def _video(self):
        sys.path.insert(0, str(self.root))  # for a project's own helper modules
        # Named after the folder, so two projects opened together do not get each other's video.
        spec = importlib.util.spec_from_file_location(f"video_{self.build.name}", self.root / "video.py")
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        return module

    @property
    def cuts(self) -> dict[str, Cut]:
        return {c.name: c for c in self._video.CUTS}

    def cut(self, name: str) -> Cut:
        if name not in self.cuts:
            raise ProjectError(f"no cut named {name!r}; video.py has {', '.join(self.cuts)}")
        return self.cuts[name]

    def look(self, cut: Cut) -> Look:
        return self._video.LOOK(self.root, self.layers, cut, self.song)

    def fingerprint(self) -> str:
        """Changes whenever anything that can alter a pixel changes."""
        h = hashlib.sha1()
        source = [p for p in self.root.rglob("*") if p.suffix in {".py", ".glsl"}]
        files = sorted(source) + sorted(ENGINE.glob("*.py")) + [ENGINE.parent / "atlas" / n for n in LOOK_FILES] + [self.features_path]
        files += sorted(p for p in self.layers.rglob("*") if p.is_file())
        for p in files:
            h.update(p.name.encode() + b"\0" + p.read_bytes())
        h.update(json.dumps({k: self.facts.get(k) for k in ("bpm", "beat0", "fps", "warp", "title", "artist")}).encode())
        return h.hexdigest()[:16]

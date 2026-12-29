"""Reusable tooling for Atlas Irwin track videos.

The engine owns timing, rendering, encoding and checks. It deliberately owns no visual style:
every drawing decision lives in a project's own ``video.py`` and shaders.
"""
from .look import Frame, Look
from .timeline import Cut, Shot, Song, ease, keyframes, ramp

__all__ = ["Cut", "Frame", "Look", "Shot", "Song", "ease", "keyframes", "ramp"]

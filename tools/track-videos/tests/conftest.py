import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


@pytest.fixture(scope="session")
def song_file(tmp_path_factory):
    """24 s at 123 bpm, first beat at 0.2 s: kick on every beat, chords, a loud second half."""
    import soundfile as sf

    sr, bpm, first, seconds = 44100, 123.0, 0.2, 24.0
    t = np.arange(int(sr * seconds)) / sr
    y = 0.03 * np.sin(2 * np.pi * 440 * t) * (0.3 + 0.7 * (t > 12))
    rng = np.random.default_rng(1)
    for i, at in enumerate(np.arange(first, seconds - 0.3, 60 / bpm)):
        n, u = int(at * sr), np.arange(int(0.2 * sr)) / sr
        y[n:n + len(u)] += 0.7 * np.sin(2 * np.pi * 55 * u) * np.exp(-u * 25)
        y[n:n + 800] += 0.05 * rng.normal(size=800) * (i % 2)
    path = tmp_path_factory.mktemp("song") / "song.wav"
    sf.write(path, y, sr)
    return path

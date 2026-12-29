"""What the song is doing: tempo grid, structure, and the per-frame signals shaders react to."""
from __future__ import annotations

import subprocess
from pathlib import Path

import numpy as np

SR = 22050


def decode(source: Path, target: Path) -> Path:
    """Decode with ffmpeg, so analysis hears exactly what the final mux will use."""
    target.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(source), "-map", "0:a:0", str(target)], check=True)
    return target


def _low_attacks(wav: Path, hop: int = 240) -> tuple[np.ndarray, np.ndarray]:
    import soundfile as sf
    from scipy.signal import butter, sosfilt

    y, sr = sf.read(wav, always_2d=True)
    low = sosfilt(butter(4, [35, 130], "band", fs=sr, output="sos"), y.mean(1))
    e = np.sqrt(np.add.reduceat(low * low, np.arange(0, len(low) - hop, hop)))
    e = np.convolve(e, np.ones(3) / 3, "same")
    flux = np.maximum(np.diff(e, prepend=0), 0)
    return np.minimum(flux, np.percentile(flux, 99)), np.arange(len(flux)) * hop / sr


def tempo(wav: Path) -> dict:
    """Constant tempo and phase from bass attacks, plus how far each 20 s window strays from it."""
    import librosa

    y, _ = librosa.load(wav, sr=SR, mono=True)
    coarse = float(np.atleast_1d(librosa.beat.beat_track(y=y, sr=SR)[0])[0])
    while coarse < 80:
        coarse *= 2
    while coarse >= 160:
        coarse /= 2
    flux, T = _low_attacks(wav)

    def comb(bpms: np.ndarray) -> np.ndarray:
        return np.array([(flux * np.exp(-2j * np.pi * T * b / 60)).sum() for b in bpms])

    wide = np.arange(coarse * 0.96, coarse * 1.04, 0.02)
    centre = wide[np.abs(comb(wide)).argmax()]
    fine = np.arange(centre - 0.03, centre + 0.03, 0.002)
    z = comb(fine)
    i = np.abs(z).argmax()
    bpm = float(fine[i])
    period = 60 / bpm
    phase = float(-np.angle(z[i]) / 2 / np.pi % 1 * period)

    drift = []
    for a in np.arange(0, max(T[-1] - 20, 1), 20):
        m = (T >= a) & (T < a + 20)
        q = (flux[m] * np.exp(-2j * np.pi * (T[m] - phase) / period)).sum()
        weight = flux[m].sum()
        drift.append({"from": float(a), "late_ms": round(float(-np.angle(q) / 2 / np.pi * period * 1000)),
                      "strength": round(float(abs(q) / weight), 2) if weight else 0.0, "weight": float(weight)})
    # A breakdown without drums says nothing about drift.
    typical = float(np.median([d["weight"] for d in drift]))
    drift = [d for d in drift if d.pop("weight") > 0.5 * typical and d["strength"] > 0.2]
    # One window far from both neighbours is a fill or a break, not the band slowing down.
    late = [d["late_ms"] for d in drift]
    lonely = [0 < i < len(late) - 1 and min(abs(late[i] - late[i - 1]), abs(late[i] - late[i + 1])) > 60
              for i in range(len(late))]
    drift = [d for d, skip in zip(drift, lonely) if not skip]
    return {"bpm": round(bpm, 3), "phase": round(phase, 3), "drift": drift}


def structure(wav: Path, bpm: float, beat0: float) -> dict:
    """Energy per bar, and the beats where bass or treble changes most: the places to cut on."""
    import soundfile as sf
    from scipy.signal import butter, sosfilt

    y, sr = sf.read(wav, always_2d=True)
    y = y.mean(1)
    period = 60 / bpm
    first = -int(beat0 / period)
    count = int((len(y) / sr - beat0) / period)
    beats = np.arange(first, count)
    changes, levels = {}, {}
    for name, band in (("low", [30, 140]), ("high", [2500, 9000])):
        x = sosfilt(butter(4, band, "band", fs=sr, output="sos"), y)
        edges = [max(0, int((beat0 + k * period - 0.03) * sr)) for k in range(first, count + 1)]
        e = np.array([np.sqrt((x[a:b] ** 2).mean()) if b > a else 0 for a, b in zip(edges, edges[1:])])
        e = levels[name] = e / (np.median(e) or 1)
        d = np.array([abs(e[k:k + 4].mean() - e[k - 4:k].mean()) for k in range(4, len(e) - 4)])
        picks = []
        for _ in range(16):
            if not len(d) or d.max() <= 0.05:
                break
            i = int(d.argmax())
            picks.append((int(beats[i + 4]), round(float(d[i]), 2)))
            d[max(0, i - 5):i + 6] = 0
        changes[name] = sorted(picks)
    # Sections start on downbeats, so the beat of the bar where changes pile up is probably beat 1.
    votes = [round(sum(v for k, v in changes["low"] + changes["high"] if k % 4 == j), 1) for j in range(4)]
    start = (-first) % 4
    bars = [{"beat": int(beats[i]), "low": round(float(levels["low"][i:i + 4].mean()), 2),
             "high": round(float(levels["high"][i:i + 4].mean()), 2)} for i in range(start, len(beats) - 3, 4)]
    return {"changes": changes, "downbeat_votes": votes, "bars": bars}


def features(wav: Path, fps: int) -> dict[str, np.ndarray]:
    """Per-frame kick, mid, hi and energy (0..~1.3), 48 spectrum bands and 36 semitones from C3."""
    import librosa
    from scipy.ndimage import gaussian_filter1d, maximum_filter1d

    y, sr = librosa.load(wav, sr=SR, mono=True)
    hop = 441  # 50 Hz
    S = np.abs(librosa.stft(y, n_fft=2048, hop_length=hop))
    f = librosa.fft_frequencies(sr=sr)
    T = np.arange(S.shape[1]) * hop / sr

    def norm(x: np.ndarray, q: float) -> np.ndarray:
        return np.clip(x / (np.percentile(x, q) or 1), 0, 1.3)

    def release(x: np.ndarray, seconds: float) -> np.ndarray:
        out, held, decay = np.zeros_like(x), 0.0, np.exp(-hop / sr / seconds)
        for i, v in enumerate(x):
            held = out[i] = max(v, held * decay)
        return out

    low = np.sqrt((S[(f > 30) & (f < 130)] ** 2).sum(0))
    kick = release(norm(np.maximum(np.diff(low, prepend=0), 0), 97), 0.13)
    H, _ = librosa.decompose.hpss(S, kernel_size=17)
    mid = release(norm(np.sqrt((H[(f > 300) & (f < 3400)] ** 2).sum(0)), 97), 0.12)
    hi = release(norm(S[f > 6000].mean(0), 97), 0.06)
    w = 75
    window = np.hanning(w) / np.hanning(w).sum()
    rms = norm(np.sqrt((S**2).sum(0)), 98)
    energy = np.convolve(np.pad(rms, w // 2, mode="edge"), window, "same")[w // 2:w // 2 + len(rms)]

    edges = np.geomspace(45, 9000, 49)
    spec = np.stack([S[(f >= a) & (f < max(b, a + 11))].mean(0) for a, b in zip(edges, edges[1:])], 1)
    spec = np.clip(spec / np.maximum(np.percentile(spec, 96, axis=0), 1e-9), 0, 1.2) ** 0.8
    spec = np.apply_along_axis(lambda x: release(x, 0.12), 0, spec)

    chop = hop - hop % 64
    C = np.abs(librosa.cqt(y, sr=sr, hop_length=chop, fmin=librosa.note_to_hz("C3"), n_bins=36, bins_per_octave=12))
    C = C / (np.percentile(C, 99.3) or 1)
    peak = C >= np.maximum(np.roll(C, 1, 0), np.roll(C, -1, 0))
    C = np.clip((C * peak - 0.22) / 0.5, 0, 1)

    t = np.arange(int(len(y) / sr * fps) + 1) / fps
    at = lambda x, times=T: np.interp(t, times, x).astype("f4")  # noqa: E731
    notes = np.stack([at(row, np.arange(C.shape[1]) * chop / sr) for row in C], 1)
    notes = np.clip(gaussian_filter1d(maximum_filter1d(notes, 5, axis=0), 1.6, axis=0) * 1.5, 0, 1)
    found = hits(y, sr)
    pairs = [responses(t, *found[n], HITS[n][2]) for n in HITS]
    bass = release(norm(np.sqrt((H[(f > 40) & (f < 160)] ** 2).sum(0)), 97), 0.10)
    push = np.stack([*(p[0] for p in pairs), at(bass)], 1)
    bounce = np.stack([*(p[1] for p in pairs), np.zeros(len(t), "f4")], 1)
    return dict(hits=push, bounce=bounce, kick=at(kick), mid=at(mid), hi=at(hi), energy=at(energy),
                spec=np.stack([at(c) for c in spec.T], 1), cqt=notes, duration=np.float64(len(y) / sr))


HITS = {"kick": (30, 120, 0.13), "snare": (180, 3500, 0.16), "hat": (7000, 11000, 0.05)}  # Hz, Hz, seconds of decay


def hits(y: np.ndarray, sr: int) -> dict[str, tuple[np.ndarray, np.ndarray]]:
    """(seconds, strength 0..1) of every kick, snare or clap, and hat, found in the percussive half of the sound."""
    import librosa

    hop = 220
    S = np.abs(librosa.stft(y, n_fft=1024, hop_length=hop))
    _, drums = librosa.decompose.hpss(S, margin=(1.0, 1.5))
    f = librosa.fft_frequencies(sr=sr, n_fft=1024)
    out = {}
    for name, (lo, hi, _) in HITS.items():
        band = np.sqrt((drums[(f >= lo) & (f < hi)] ** 2).sum(0))
        rise = np.maximum(np.diff(band, prepend=0), 0)
        rise = rise / (np.percentile(rise, 99.3) or 1)
        at = librosa.util.peak_pick(rise, pre_max=6, post_max=6, pre_avg=25, post_avg=25, delta=0.28, wait=10)
        out[name] = (at * hop / sr, np.clip(rise[at], 0, 1))
    return out


def responses(t: np.ndarray, at: np.ndarray, strength: np.ndarray, decay: float) -> tuple[np.ndarray, np.ndarray]:
    """For each moment: an envelope that starts exactly on the hit, and a spring that is pushed by it.

    An envelope suits light and ink. The spring suits anything with weight: it swings past zero and settles.
    """
    glow, spring = np.zeros(len(t)), np.zeros(len(t))
    for a, s in zip(at, strength):
        i, j = np.searchsorted(t, (a, a + 1.6))
        age = t[i:j] - a
        glow[i:j] = np.maximum(glow[i:j], s * np.exp(-age / decay))
        spring[i:j] += s * 1.6 * np.exp(-age / 0.22) * np.sin(2 * np.pi * 2.6 * age)
    return glow.astype("f4"), np.clip(spring, -1.5, 1.5).astype("f4")


def alignment(reference: Path, other: Path) -> tuple[float, float]:
    """(seconds by which `other` starts later than `reference`, similarity 0..1)."""
    import librosa
    from scipy.signal import correlate

    a, b = (librosa.load(p, sr=SR, mono=True)[0] for p in (reference, other))
    a, b = a / (np.linalg.norm(a) or 1), b / (np.linalg.norm(b) or 1)
    c = correlate(b, a, "full", method="fft")
    reach = SR * 5
    mid = len(a) - 1
    lo = max(0, mid - reach)
    i = lo + int(np.abs(c[lo:mid + reach]).argmax())
    return (i - mid) / SR, float(abs(c[i]))

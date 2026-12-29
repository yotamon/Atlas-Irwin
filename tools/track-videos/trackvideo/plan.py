"""An edit skeleton from the song: sections, suggested shot lengths, and the best stretch for a Reel."""
from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np

# Beats per shot. Quiet parts earn long looks; a drop can move faster without feeling nervous.
PACE = {"intro": 16, "groove": 8, "build": 8, "drop": 8, "break": 16, "outro": 16}


@dataclass
class Section:
    kind: str
    start: int
    end: int
    bass: float
    treble: float

    @property
    def beats(self) -> int:
        return self.end - self.start


def sections(bars: list[dict], phrase: int = 2) -> list[Section]:
    """Split on phrase boundaries (8 beats by default) where the bass or treble level really changes."""
    if len(bars) < 2 * phrase:
        raise ValueError("the song is too short to plan")
    # Phrases count from beat 0, so an upbeat before it does not shift every boundary.
    offset = next(i for i, b in enumerate(bars) if b["beat"] % (4 * phrase) == 0)
    marks = ([0] if offset else []) + list(range(offset, len(bars), phrase))
    if len(bars) - marks[-1] < phrase and len(marks) > 1:
        marks.pop()
    spans = list(zip(marks, marks[1:] + [len(bars)]))
    level = np.array([[np.mean([b[k] for b in bars[a:z]]) for k in ("low", "high")] for a, z in spans])
    full = np.maximum(np.percentile(level, 80, axis=0), 1e-6)
    level = level / full
    groups = [[0]]
    for i in range(1, len(spans)):
        base = level[groups[-1]].mean(0)
        moved = np.abs(level[i] - base)
        if moved[0] > 0.3 or moved[1] > 0.45:
            groups.append([i])
        else:
            groups[-1].append(i)
    out: list[Section] = []
    for n, g in enumerate(groups):
        bass, treble = level[g].mean(0)
        start = bars[spans[g[0]][0]]["beat"]
        end = bars[spans[g[-1]][1] - 1]["beat"] + 4
        before = out[-1] if out else None
        if bass < 0.55:
            kind = "intro" if n == 0 else "outro" if n == len(groups) - 1 else "break"
        elif before and before.bass < 0.55 <= bass and bass > 0.75:
            kind = "drop"
        else:
            kind = "groove"
        out.append(Section(kind, start, end, round(float(bass), 2), round(float(treble), 2)))
    merged: list[Section] = []
    for s in out:
        if merged and s.kind == merged[-1].kind and s.kind != "drop" or merged and s.kind == "groove" and merged[-1].kind == "drop":
            last = merged[-1]
            total = last.beats + s.beats
            last.bass = round((last.bass * last.beats + s.bass * s.beats) / total, 2)
            last.treble = round((last.treble * last.beats + s.treble * s.beats) / total, 2)
            last.end = s.end
        else:
            merged.append(s)
    # The phrase that leads into a drop is where tension belongs.
    result: list[Section] = []
    for s, after in zip(merged, merged[1:] + [None]):
        if after and after.kind == "drop" and s.kind in ("break", "intro") and s.beats >= 24:
            result += [Section(s.kind, s.start, s.end - 8, s.bass, s.treble),
                       Section("build", s.end - 8, s.end, s.bass, s.treble)]
        else:
            result.append(s)
    return result


def shots(parts: list[Section]) -> list[tuple[int, str]]:
    """(beat, section kind) for a first pass at the edit."""
    return [(b, s.kind) for s in parts for b in range(s.start, s.end, PACE[s.kind]) if s.end - b >= 4]


def reel_windows(parts: list[Section], beat_seconds: float, seconds: float = 32, lead: int = 8) -> list[dict]:
    """Stretches of about `seconds` that open with `lead` beats of tension and then drop, best first."""
    length = max(8, round(seconds / beat_seconds / 8) * 8)
    last = parts[-1].end
    out = []
    for i, s in enumerate(parts):
        if s.kind != "drop":
            continue
        start = max(s.start - lead, parts[0].start)
        if start + length > last:
            continue
        inside = [(max(0, min(p.end, start + length) - max(p.start, s.start)), p) for p in parts]
        power = sum(n * (p.bass + 0.5 * p.treble) for n, p in inside) / length
        contrast = s.bass - parts[i - 1].bass if i else 0
        out.append({"start": start, "end": start + length, "drop": s.start,
                    "seconds": round(length * beat_seconds, 1), "score": round(power + contrast, 2)})
    return sorted(out, key=lambda w: -w["score"])


def as_dict(parts: list[Section], beat_seconds: float) -> dict:
    return {"sections": [asdict(s) for s in parts], "shots": shots(parts), "reels": reel_windows(parts, beat_seconds)}

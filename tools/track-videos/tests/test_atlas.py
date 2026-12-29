"""The house style: print craft, cover reading, planning, and the review."""
import cv2
import numpy as np
import pytest

from atlas import cover, ink, looks, motion, review
from trackvideo import plan


@pytest.mark.parametrize("technique", ink.TECHNIQUES)
def test_ink_covers_exactly_the_tone_asked_for(technique):
    tile = ink.tile(technique)
    for tone in (0.1, 0.5, 0.9):
        assert (tile < tone).mean() == pytest.approx(tone, abs=0.01)
    seam = np.abs(tile[:, 0] - tile[:, -1]).mean()
    inside = np.abs(np.diff(tile, axis=1)).mean()
    assert seam < 2 * inside  # repeats without a visible edge


def bars(levels):
    return [{"beat": 4 * i, "low": low, "high": high} for i, (low, high) in enumerate(levels)]


def test_plan_finds_the_drop_and_a_reel_around_it():
    parts = plan.sections(bars([(0.1, 0.2)] * 8 + [(1, 1)] * 24 + [(0.1, 0.2)] * 8))
    assert [(p.kind, p.start, p.end) for p in parts] == [
        ("intro", 0, 24), ("build", 24, 32), ("drop", 32, 128), ("outro", 128, 160)]
    best = plan.reel_windows(parts, 0.5)[0]
    assert (best["start"], best["end"], best["drop"]) == (24, 88, 32)


def test_strobing_is_told_apart_from_busy_movement():
    fps, n = 24, 48
    still = np.full((n, 12, 12), 0.3)
    assert review.flashes(still, fps) == ([], [])
    strobe = still.copy()
    strobe[::4] = strobe[1::4] = 0.7  # the whole picture, six times a second
    assert review.flashes(strobe, fps)[0]
    corner = still.copy()
    corner[:, :6, :7] = strobe[:, :6, :7]  # a little over a quarter of it
    assert review.flashes(corner, fps)[0]
    rows = np.arange(12)[None, :, None]
    moving = 0.3 + 0.2 * np.sin(2 * np.pi * (np.arange(n)[:, None, None] / 4.8 + rows / 4)) * np.ones((1, 1, 12))
    together, busy = review.flashes(moving, fps)
    assert not together and busy
    slow = 0.3 + 0.2 * np.sin(2 * np.pi * np.arange(n) / 24)[:, None, None] * np.ones((1, 12, 12))
    assert review.flashes(slow, fps) == ([], [])


def test_likeness():
    rng = np.random.default_rng(2)
    night = [cv2.GaussianBlur(rng.integers(0, 90, (90, 160, 3), np.uint8), (0, 0), 3) for _ in range(6)]
    paper = [255 - f // 2 for f in night]
    a, b, c = looks.signature(night[:3]), looks.signature(night[3:]), looks.signature(paper)
    assert looks.distance(a, a) == 0
    assert looks.distance(a, b) < looks.TOO_CLOSE < looks.NEAR < looks.distance(a, c)


def test_suggestions_avoid_earlier_looks():
    earlier = looks.load()
    assert any(e["name"] == "love-like-this" for e in earlier)
    for e in earlier:
        assert set(e["axes"]) == set(looks.AXES) and all(v in looks.AXES[k] for k, v in e["axes"].items())
    picks = looks.suggest(earlier, "A Song")
    assert picks == looks.suggest(earlier, "A Song")
    assert min(looks.axis_distance(p, e["axes"]) for p in picks for e in earlier) > 0.6


def test_an_unreleased_look_never_lands_in_the_public_repository(monkeypatch, tmp_path):
    monkeypatch.setenv("TRACKVIDEO_LOOKS", str(tmp_path / "missing"))
    with pytest.raises(FileNotFoundError):
        looks.remember("secret", "Secret", "", {}, {}, released=False)
    monkeypatch.setenv("TRACKVIDEO_LOOKS", str(tmp_path))
    assert looks.remember("secret", "Secret", "", {}, {}, released=False).parent == tmp_path


def test_cover_layout_and_inks():
    page = np.full((900, 900, 3), (221, 237, 244), np.uint8)
    page[130:770, 130:770] = (18, 17, 19)
    page[300:600, 300:600] = (79, 101, 240)
    cv2.putText(page, "ATLAS IRWIN", (130, 100), cv2.FONT_HERSHEY_SIMPLEX, 1.4, (17, 17, 17), 5)
    cv2.putText(page, "A SONG", (590, 840), cv2.FONT_HERSHEY_SIMPLEX, 1.4, (17, 17, 17), 5)
    found = cover.layout(page)
    assert np.allclose(found.art, (130, 130, 640, 640), atol=6)
    assert found.artist.shape[1] > found.title.shape[1] > 60
    x, y, w, h = found.art
    names = cover.inks(page[y:y + h, x:x + w], 4)
    assert names[0][1] > names[1][1] > 0.15
    with pytest.raises(ValueError):
        cover.layout(np.zeros((300, 300, 3), np.uint8))


def test_poses_strike_on_the_beat_and_settle():
    keys = [(0, 0), (2, 10)]
    assert motion.poses(keys, 1.5, .5) == 0
    assert motion.poses(keys, 8, .5) == pytest.approx(10, abs=.05)
    path = [motion.poses(keys, b, .5) for b in np.linspace(1.5, 4, 100)]
    assert max(path) > 10.2 and min(path) < 0  # overshoot and wind-up

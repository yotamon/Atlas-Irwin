import math

import pytest

from trackvideo import Cut, Shot, Song, keyframes, ramp
from trackvideo.output import phone_settings, pieces, safe_name, touches

SONG = Song("T", 120, 0.5, 60.0)


def test_beats_and_seconds_are_inverse_even_with_drift():
    drifting = Song("T", 120, 0.5, 60.0, warp=((0, 30, 60), (0, 0.08, -0.05)))
    for song in (SONG, drifting):
        for beat in (-1, 0, 17.5, 100):
            assert song.beat(song.seconds(beat)) == pytest.approx(beat, abs=1e-6)


def test_cut_ranges():
    full = Cut("full", 1920, 1080, [Shot(-1, "a"), Shot(8, "b")])
    assert full.frame_range(SONG) == (0, 1440)
    assert full.shots[0].end == 8
    reel = Cut("reel", 1080, 1920, [Shot(16, "a")], start=16, end=80)
    assert reel.frame_range(SONG) == (204, 768)
    assert [full.shot_index(b) for b in (-9, 0, 7.99, 8, 99)] == [0, 0, 0, 1, 1]


def test_shots_must_be_in_order():
    with pytest.raises(ValueError, match="does not come after"):
        Cut("x", 16, 9, [Shot(8, "a"), Shot(8, "b")])


def test_camera_passes_through_keys_without_overshoot():
    cam = [(0, 0, 0, 1), (4, 1, 0, 2), (8, 1, 0, 8)]
    assert keyframes(cam, 4) == pytest.approx([1, 0, 2, 0])
    assert all(0 <= keyframes(cam, b / 10)[0] <= 1 for b in range(81))
    assert keyframes([(0, 0, 0, 1), (2, 0, 0, 4)], 1)[2] == pytest.approx(2)  # halfway in log zoom
    assert keyframes((1, 2, 3), 5) == [1, 2, 3, 0]
    assert ramp(0, 4, 1, 3)(2) == 2 and ramp(0, 4, 1, 3)(9) == 3


def test_pieces_cover_every_frame_once():
    plan = pieces(100, 1000, 144)
    assert [n for a, c in plan for n in range(a, a + c)] == list(range(100, 1100))


def test_redo_only_touches_named_beats():
    hit = [p for p in pieces(0, 1440, 144) if touches(p, SONG, [(20, 24)])]
    assert hit == [(144, 144), (288, 144)]  # beat 20 is frame 252, beat 24 is frame 300


@pytest.mark.parametrize("seconds", [15, 33, 100, 232, 420])
@pytest.mark.parametrize("size", [(1920, 1080), (1080, 1920)])
def test_phone_file_stays_under_the_limit(seconds, size):
    s = phone_settings(*size, seconds)
    assert (s["video"] + s["audio"]) * 1000 / 8 * seconds < 24_000_000
    assert s["width"] % 2 == s["height"] % 2 == 0
    assert math.isclose(s["width"] / s["height"], size[0] / size[1], rel_tol=0.01)


def test_names_are_safe_for_every_disk():
    assert safe_name("What's / this: a \"test\"?") == "Whats this a test"

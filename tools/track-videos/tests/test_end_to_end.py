"""From a song and a cover to checked files, with the untouched template."""
import json
import shutil

import cv2
import numpy as np
import pytest

from trackvideo import audio, cli, output
from trackvideo.project import Project, ProjectError


def gl_works():
    try:
        import moderngl

        moderngl.create_context(standalone=True, backend="egl")
        return True
    except Exception:
        return False


def test_measured_tempo(song_file):
    found = audio.tempo(song_file)
    assert found["bpm"] == pytest.approx(123, abs=0.05)
    assert found["phase"] == pytest.approx(0.2, abs=0.03)


def test_a_long_song_still_fits_the_shared_folder():
    assert output.best_rate(32) == 18000
    assert (output.best_rate(420) + 320) * 1000 / 8 * 420 <= 450e6


def test_replacement_audio_is_aligned(song_file, tmp_path):
    late = tmp_path / "late.wav"
    output.ffmpeg("-i", song_file, "-af", "adelay=50:all=1", late)
    seconds, similar = audio.alignment(song_file, late)
    assert seconds == pytest.approx(0.05, abs=0.001) and similar > 0.95


@pytest.mark.skipif(not gl_works() or not shutil.which("ffmpeg"), reason="needs EGL and ffmpeg")
def test_template_to_delivery(song_file, tmp_path, monkeypatch):
    monkeypatch.setenv("TRACKVIDEO_HOME", str(tmp_path / "home"))
    cover = np.zeros((300, 300, 3), np.uint8)
    cover[:, :150] = (0, 0, 255)  # left half red
    cover[:, 150:] = (255, 0, 0)
    cv2.imwrite(str(tmp_path / "cover.png"), cover)
    root = tmp_path / "a-song"

    def tv(*args):
        monkeypatch.setattr("sys.argv", ["tv", *map(str, args)])
        cli.main()

    tv("new", root, "--title", "A Song", "--audio", song_file, "--cover", tmp_path / "cover.png")
    tv("analyze", root)
    assert json.loads((root / "song.json").read_text())["bpm"] == pytest.approx(123, abs=0.05)
    tv("prepare", root)
    video = root / "video.py"
    video.write_text(video.read_text().replace("1080, 1920, VERTICAL, start=0, end=64", "108, 192, VERTICAL, start=4, end=20"))

    project = Project(root)
    cut = project.cut("reel")
    output.render(project, cut)
    folder = project.build / "cuts" / "reel"
    made = {p.name: p.stat().st_mtime_ns for p in folder.glob("0*.mp4")}
    assert len(made) == 2
    output.render(project, cut)  # nothing to do
    assert made == {p.name: p.stat().st_mtime_ns for p in folder.glob("0*.mp4")}
    output.render(project, cut, redo=[(4, 5)])  # only the first piece
    again = {p.name: p.stat().st_mtime_ns for p in folder.glob("0*.mp4")}
    assert [made[n] != again[n] for n in sorted(made)] == [True, False]

    files = output.deliver(project, cut, tmp_path / "out", audio=song_file)
    assert [f.name for f in files] == ["Atlas Irwin - A Song (Reels and Stories).mp4",
                                      "Atlas Irwin - A Song (Reels and Stories, phone).mp4"]
    picture = output.Renderer(project.look(cut), project.features).frame(100)
    left, right = picture[96, 20].astype(int), picture[96, 90].astype(int)
    assert left[0] > 200 > 50 > left[2] and right[2] > 200 > 50 > right[0]  # colours and sides survive

    with pytest.raises(ProjectError, match="does not match"):
        noise = tmp_path / "noise.wav"
        output.ffmpeg("-f", "lavfi", "-i", "anoisesrc=d=24:c=pink", noise)
        output.deliver(project, cut, tmp_path / "out", audio=noise)


@pytest.mark.skipif(not gl_works(), reason="needs EGL")
def test_held_drawings_and_motion_blur(song_file, tmp_path, monkeypatch):
    monkeypatch.setenv("TRACKVIDEO_HOME", str(tmp_path / "home"))
    cv2.imwrite(str(tmp_path / "cover.png"), np.zeros((64, 64, 3), np.uint8))
    root = tmp_path / "bar"
    for args in (["new", root, "--title", "Bar", "--audio", song_file, "--cover", tmp_path / "cover.png"], ["analyze", root]):
        monkeypatch.setattr("sys.argv", ["tv", *map(str, args)])
        cli.main()
    (root / "scenes" / "bar.glsl").write_text("vec3 scene(vec2 p){return vec3(step(abs(p.x-mod(uT*4.,2.)+1.),.1));}")
    (root / "video.py").write_text(
        "from atlas import AtlasLook\nfrom trackvideo import Cut, Shot\n"
        "class LOOK(AtlasLook):\n    hold = 2\n"
        "CUTS = [Cut('held', 96, 96, [Shot(0, 'bar')], start=0), Cut('blurred', 96, 96, [Shot(0, 'bar')], start=0, shutter=8)]\n")
    project = Project(root)
    held = output.Renderer(project.look(project.cut("held")), project.features)
    first = project.cut("held").frame_range(project.song)[0] + 1
    same = [np.array_equal(held.frame(first + i), held.frame(first + i + 1)) for i in range(4)]
    assert same in ([True, False, True, False], [False, True, False, True])

    blurred = output.Renderer(project.look(project.cut("blurred")), project.features)
    blurred.look.hold = held.look.hold = 1
    n = first + 5
    sharp, soft = held.frame(n)[48, :, 0], blurred.frame(n)[48, :, 0]
    assert (soft > 10).sum() > (sharp > 10).sum() + 2  # smeared along the movement

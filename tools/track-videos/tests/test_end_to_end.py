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

"""Frames to files: parallel resumable rendering, then encoding, muxing and checking the deliverables."""
from __future__ import annotations

import json
import math
import multiprocessing
import os
import re
import shutil
import subprocess
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import numpy as np

from .project import Project, ProjectError
from .renderer import Renderer
from .timeline import Cut, Song

BT709 = ["-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-pix_fmt", "yuv420p"]
PIECE_SECONDS = 6
PHONE_LIMIT = 25_000_000  # the Claude Android app may not open anything larger
BEST_LIMIT = 450e6  # the project folder refuses files of about 500 MB
PHONE_TARGET = 23_000_000


def ffmpeg(*args: str) -> None:
    done = subprocess.run(["ffmpeg", "-v", "error", "-y", *map(str, args)], capture_output=True, text=True)
    if done.returncode:
        raise RuntimeError(f"ffmpeg failed: {done.stderr.strip()[-2000:]}")


# -- rendering ------------------------------------------------------------------------------------
def pieces(first: int, count: int, size: int) -> list[tuple[int, int]]:
    """(first frame, frame count) for each independently rendered piece."""
    return [(a, min(size, first + count - a)) for a in range(first, first + count, size)]


def touches(piece: tuple[int, int], song: Song, spans: list[tuple[float, float]]) -> bool:
    a, b = (song.beat(n / song.fps) for n in (piece[0], sum(piece)))
    return any(a <= hi and b >= lo for lo, hi in spans)


_renderer: Renderer | None = None
_fps = 24


def _start(root: str, cut: str, scale: float, supersample: int | None) -> None:
    global _renderer, _fps
    project = Project(root)
    _renderer = Renderer(project.look(project.cut(cut)), project.features, scale, supersample)
    _fps = project.song.fps


def _render_piece(first: int, count: int, target: str) -> str:
    r, part = _renderer, f"{target}.part.mp4"
    assert r is not None
    ff = subprocess.Popen(
        ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{r.width}x{r.height}",
         "-r", str(_fps), "-i", "-", "-vf", "scale=out_color_matrix=bt709:out_range=tv", "-c:v", "libx264",
         "-preset", "veryfast", "-crf", "14", *BT709, "-threads", "1", part], stdin=subprocess.PIPE)
    try:
        for n in range(first, first + count):
            if multiprocessing.parent_process() and not multiprocessing.parent_process().is_alive():
                raise SystemExit("the render was stopped")  # or this worker would go on, writing into the next render's files
            ff.stdin.write(r.frame(n).tobytes())
    finally:
        ff.stdin.close()
        code = ff.wait()
    if code:
        raise RuntimeError(f"ffmpeg stopped with code {code} on {target}")
    os.replace(part, target)
    return target


def render(project: Project, cut: Cut, *, redo: list[tuple[float, float]] | None = None, keep: bool = False,
           scale: float = 1.0, supersample: int | None = None, span: tuple[float, float] | None = None,
           folder: Path | None = None, say=print) -> Path:
    """Render a cut (or a span of beats) into one silent file. Finished pieces survive an interruption."""
    song = project.song
    first, count = cut.frame_range(song)
    if span:
        a, b = max(first, song.frame(span[0])), min(first + count, song.frame(span[1]))
        if b <= a:
            raise ProjectError("that span of beats is outside the cut")
        first, count = a, b - a
    folder = folder or project.build / "cuts" / cut.name
    folder.mkdir(parents=True, exist_ok=True)
    state, now = folder / "state.json", project.fingerprint()
    wanted = {"first": first, "count": count, "size": [cut.width, cut.height, scale, supersample or cut.supersample]}
    old = json.loads(state.read_text()) if state.is_file() else None
    plan = pieces(first, count, PIECE_SECONDS * song.fps)
    path = lambda p: folder / f"{p[0]:06d}.mp4"  # noqa: E731

    if old and old["wanted"] != wanted:
        redo, keep, old = None, False, None
    if old and old["fingerprint"] != now and not redo and not keep:
        old = None  # something changed and nobody said it was contained, so nothing old can be trusted
    if not old:
        for p in folder.glob("*.mp4"):
            p.unlink()
    for p in plan:
        if redo and touches(p, song, redo):
            path(p).unlink(missing_ok=True)
    state.write_text(json.dumps({"fingerprint": now, "wanted": wanted}))

    todo = [p for p in plan if not path(p).is_file()]
    silent = folder / "silent.mov"
    if todo:
        silent.unlink(missing_ok=True)
        workers = min(len(todo), os.cpu_count() or 1)
        say(f"{cut.name}: {len(todo)} of {len(plan)} pieces to render, {workers} at a time")
        # One software-GL thread per worker: parallel workers beat a parallel rasteriser.
        os.environ["LP_NUM_THREADS"] = os.environ["OMP_NUM_THREADS"] = "1"
        started, done = time.time(), 0
        with ProcessPoolExecutor(workers, multiprocessing.get_context("spawn"), _start,
                                 (str(project.root), cut.name, scale, supersample)) as pool:
            jobs = [pool.submit(_render_piece, *p, str(path(p))) for p in todo]
            try:
                for job in as_completed(jobs):
                    job.result()
                    done += 1
                    left = (time.time() - started) / done * (len(todo) - done)
                    say(f"{cut.name}: {done}/{len(todo)}, about {left / 60:.0f} min left")
            except BaseException:
                pool.shutdown(cancel_futures=True)
                raise
    listing = folder / "pieces.txt"
    listing.write_text("".join(f"file '{path(p).name}'\n" for p in plan))
    ffmpeg("-f", "concat", "-safe", "0", "-i", listing, "-c", "copy", silent)
    return silent


# -- delivery -------------------------------------------------------------------------------------
def phone_settings(width: int, height: int, seconds: float) -> dict:
    """The sharpest picture that keeps a clip openable on a phone."""
    audio = 128 if seconds > 90 else 192
    video = min(5400, int(PHONE_TARGET * 8 / seconds / 1000 - audio))
    if video < 150:
        raise ProjectError("too long to fit in a phone-sized file")
    short = 480 if video < 1000 else 540 if video < 1800 else 720 if video < 3500 else 1080
    scale = min(1.0, short / min(width, height))
    return {"audio": audio, "video": video, "width": round(width * scale / 2) * 2, "height": round(height * scale / 2) * 2}


def best_rate(seconds: float, most: int = 18000) -> int:
    """kbit/s for the best-quality file: 18 Mbit/s, less for a long song so the shared folder can hold the file."""
    return min(most, int(BEST_LIMIT * 8 / seconds / 1000 - 384))


def uhd_settings(cut: Cut) -> dict:
    """Twice the size on each side. The scene is drawn at that size anyway for a cut with supersample=2, so the
    drawing, its lines and its dots stay the same and only the final shrink is left out."""
    return {"scale": 2.0, "supersample": max(1, cut.supersample // 2)}


def safe_name(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s().,&-]", "", text)).strip()


def audio_filter(cut: Cut, seconds: float) -> list[str]:
    chain = []
    if cut.audio_fade_in:
        chain.append(f"afade=t=in:d={cut.audio_fade_in}")
    if cut.audio_fade_out:
        chain.append(f"afade=t=out:st={seconds - cut.audio_fade_out:.4f}:d={cut.audio_fade_out}")
    return ["-af", ",".join(chain)] if chain else []


def deliver(project: Project, cut: Cut, out: Path, audio: Path | None = None, say=print, uhd: bool = False) -> list[Path]:
    """Mux the rendered cut with the song into a best-quality file and a phone file, then check both.

    With uhd, make only the 4K master, from `render --uhd`.
    """
    song = project.song
    silent = project.build / "cuts" / (cut.name + "-4k" * uhd) / "silent.mov"
    if not silent.is_file():
        raise ProjectError(f"run `tv render {project.root} {cut.name}{' --uhd' * uhd}` first")
    if json.loads((silent.parent / "state.json").read_text())["fingerprint"] != project.fingerprint():
        say(f"note: {project.slug} changed after {cut.name} was rendered; this delivers the earlier render")
    first, count = cut.frame_range(song)
    seconds, start = count / song.fps, first / song.fps
    source = audio or project.input("audio")
    if audio:
        from .audio import alignment, decode

        late, similar = alignment(project.wav, decode(audio, project.build / "replacement.wav"))
        if similar < 0.8:
            raise ProjectError(f"the new audio does not match the analysed song (similarity {similar:.2f}); "
                               "if it is a new mix, set it in song.json and run analyze again")
        say(f"new audio matches ({similar:.2f}) and starts {late * 1000:+.0f} ms from the analysed one; aligned")
        start += late
    # A replacement can start earlier than the original, which needs silence rather than a seek.
    lead = ["-ss", f"{start:.6f}"] if start >= 0 else ["-itsoffset", f"{-start:.6f}"]
    inputs = ["-i", silent, *lead, "-i", source, "-map", "0:v:0", "-map", "1:a:0", "-t", f"{seconds:.6f}",
              *audio_filter(cut, seconds)]
    label = cut.label or cut.name
    base = f"{safe_name(song.artist)} - {safe_name(song.title)} ({safe_name(label)}"
    out.mkdir(parents=True, exist_ok=True)
    best, phone = out / f"{base}).mp4", out / f"{base}, phone).mp4"
    tail = [*BT709, "-ar", "48000", "-movflags", "+faststart"]
    # Encode locally, then copy: the shared folder is a network mount.
    local = project.build / "deliver"
    local.mkdir(exist_ok=True)
    if uhd:
        master = out / f"{base}, 4K).mp4"
        rate = best_rate(seconds, 36000)
        say(f"{cut.name}: encoding the 4K master at {rate / 1000:.0f} Mbit/s")
        ffmpeg(*inputs, "-c:v", "libx265", "-preset", "fast", "-x265-params", "log-level=error", "-tag:v", "hvc1",
               "-b:v", f"{rate}k", "-maxrate", f"{int(rate * 1.45)}k", "-bufsize", f"{rate * 2}k",
               "-c:a", "aac", "-b:a", "384k", *tail, local / "4k.mp4")
        problems = check(local / "4k.mp4", (cut.width * 2, cut.height * 2), count, song.fps)
        if problems:
            raise RuntimeError(f"{master.name}: " + "; ".join(problems))
        shutil.copyfile(local / "4k.mp4", master)
        say(f"checked and saved {master} ({master.stat().st_size / 1e6:.0f} MB)")
        return [master]
    say(f"{cut.name}: encoding the best-quality file")
    rate = best_rate(seconds)
    ffmpeg(*inputs, "-c:v", "libx264", "-preset", "medium", "-b:v", f"{rate}k",
           "-maxrate", f"{int(rate * 1.45)}k", "-bufsize", f"{rate * 2}k",
           "-c:a", "aac", "-b:a", "384k", *tail, local / "best.mp4")
    s = phone_settings(cut.width, cut.height, seconds)
    say(f"{cut.name}: encoding the phone file, {s['width']}x{s['height']}")
    log = local / "twopass"
    picture = ["-vf", f"scale={s['width']}:{s['height']}:flags=lanczos", "-c:v", "libx264", "-preset", "slow",
               "-b:v", f"{s['video']}k", "-passlogfile", log]
    ffmpeg("-i", silent, "-t", f"{seconds:.6f}", *picture, "-pass", "1", "-an", "-f", "null", "/dev/null")
    ffmpeg(*inputs, *picture, "-pass", "2", "-c:a", "aac", "-b:a", f"{s['audio']}k", *tail, local / "phone.mp4")
    for made, final, size in ((local / "best.mp4", best, (cut.width, cut.height)),
                              (local / "phone.mp4", phone, (s["width"], s["height"]))):
        problems = check(made, size, count, song.fps, PHONE_LIMIT if final is phone else None)
        if problems:
            raise RuntimeError(f"{final.name}: " + "; ".join(problems))
        shutil.copyfile(made, final)
        say(f"checked and saved {final} ({final.stat().st_size / 1e6:.0f} MB)")
    return [best, phone]


def canvas(project: Project, cut: Cut, beat: float, target: Path, seconds: float = 7.5, say=print) -> Path:
    """A silent, seamless loop for Spotify Canvas (vertical, 3 to 8 s): plays forward, then back to where it began."""
    if cut.width * 16 != cut.height * 9:
        raise ProjectError("Canvas needs a 9:16 cut")
    if not 3 <= seconds <= 8:
        raise ProjectError("Canvas must last 3 to 8 seconds")
    song = project.song
    half = round(seconds * song.fps / 2) + 1
    first, count = cut.frame_range(song)
    start = song.frame(beat)
    if start < first or start + half > first + count:
        raise ProjectError("that beat is too close to the edge of the cut")
    span = (song.beat(start / song.fps), song.beat((start + half) / song.fps))
    silent = render(project, cut, span=span, folder=project.build / "canvas" / cut.name, say=say)
    target.parent.mkdir(parents=True, exist_ok=True)
    # The turning frames appear once each, so nothing sticks at either end.
    ffmpeg("-i", silent, "-filter_complex",
           f"[0:v]split[a][b];[b]trim=start_frame=1:end_frame={half - 1},setpts=PTS-STARTPTS,reverse[r];[a][r]concat=n=2:v=1",
           "-an", "-c:v", "libx264", "-preset", "slow", "-crf", "17", *BT709, "-movflags", "+faststart", target)
    return target


def thumbnail(picture, target: Path) -> Path:
    """1280x720 JPEG under the 2 MB that YouTube accepts."""
    import cv2

    if picture.shape[1] * 9 != picture.shape[0] * 16:
        raise ProjectError("a thumbnail needs a 16:9 cut")
    small = cv2.resize(picture, (1280, 720), interpolation=cv2.INTER_AREA)
    target.parent.mkdir(parents=True, exist_ok=True)
    for quality in range(95, 40, -5):
        done, data = cv2.imencode(".jpg", small, [cv2.IMWRITE_JPEG_QUALITY, quality])
        if done and len(data) < 1_950_000:
            target.write_bytes(data.tobytes())
            return target
    raise ProjectError("the thumbnail does not fit in 2 MB")


def check(path: Path, size: tuple[int, int], frames: int, fps: int, limit: int | None = None) -> list[str]:
    """Problems with a finished file, as plain sentences. Empty means it is good to send."""
    probe = json.loads(subprocess.run(
        ["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(path)],
        check=True, capture_output=True, text=True).stdout)["streams"]
    problems = []
    video = next((s for s in probe if s["codec_type"] == "video"), None)
    sound = next((s for s in probe if s["codec_type"] == "audio"), None)
    if not video or not sound:
        return ["picture or sound is missing"]
    if (video["width"], video["height"]) != size:
        problems.append(f"picture is {video['width']}x{video['height']}, expected {size[0]}x{size[1]}")
    if abs(int(video["nb_frames"]) - frames) > 0:
        problems.append(f"{video['nb_frames']} frames, expected {frames}")
    if video.get("color_space") != "bt709":
        problems.append("colours are not tagged bt709")
    if abs(float(sound["duration"]) - frames / fps) > 0.15:
        problems.append(f"sound lasts {float(sound['duration']):.2f} s, picture {frames / fps:.2f} s")
    if limit and path.stat().st_size > limit:
        problems.append(f"{path.stat().st_size / 1e6:.1f} MB is too large for a phone")
    log = subprocess.run(["ffmpeg", "-i", str(path), "-vf", "blackdetect=d=0.4:pix_th=0.08", "-af", "volumedetect",
                          "-f", "null", "-"], capture_output=True, text=True).stderr
    for a, b in re.findall(r"black_start:([\d.]+) black_end:([\d.]+)", log):
        if float(a) > 2 and float(b) < frames / fps - 3:
            problems.append(f"black picture from {float(a):.1f} s to {float(b):.1f} s")
    peak = re.search(r"max_volume: (-?[\d.]+|-inf) dB", log)
    if not peak or peak[1] == "-inf" or float(peak[1]) < -40:
        problems.append("sound is silent")
    return problems


# -- looking at it --------------------------------------------------------------------------------
def sheet(renderer: Renderer, beats: list[float], columns: int) -> np.ndarray:
    """A labelled BGR contact sheet."""
    import cv2

    tiles = []
    for b in beats:
        n = renderer.song.frame(b)
        tile = renderer.frame(n)[..., ::-1].copy()
        shot = renderer.cut.shots[renderer.cut.shot_index(b)]
        text = f"{b:g} {shot.scene} {max(n, 0) / renderer.song.fps:.1f}s"
        for colour, weight in (((0, 0, 0), 4), ((255, 255, 255), 1)):
            cv2.putText(tile, text, (8, tile.shape[0] - 10), 0, 0.55, colour, weight, cv2.LINE_AA)
        tiles.append(tile)
    tiles += [np.zeros_like(tiles[0])] * (math.ceil(len(tiles) / columns) * columns - len(tiles))
    return np.vstack([np.hstack(tiles[i:i + columns]) for i in range(0, len(tiles), columns)])

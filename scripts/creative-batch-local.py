#!/usr/bin/env python3
"""Offline, operator-only creative batch proof. No app, network or job-queue integration."""
import argparse
import hashlib
import json
import math
import subprocess
import tempfile
from pathlib import Path

FPS = 30
PROFILES = {"preview": (720, 1280), "full-hd": (1080, 1920)}
VARIANTS = (
    ("editorial", 15, 0, (0, 1, 2), 60),
    ("club-motion", 15, 4, (1, 2, 0), 60),
    ("extended-discovery", 30, 2, (2, 0, 1), 90),
)


def plan(start, duration, beats, spacing):
    """Use supplied rhythm anchors only; fixed cadence is explicitly labelled."""
    if duration not in (15, 30) or not math.isfinite(start) or start < 0:
        raise ValueError("Invalid source window")
    if len(beats) > 20000 or any(not math.isfinite(b) for b in beats):
        raise ValueError("Invalid rhythm anchors")
    end = duration * FPS
    anchors = sorted({round((b - start) * FPS) for b in beats if start < b < start + duration})
    cuts = [0]
    for anchor in anchors:
        if anchor - cuts[-1] >= spacing and end - anchor >= spacing:
            cuts.append(anchor)
    cuts.append(end)
    if len(cuts) < 3 or any(b - a > 2 * spacing for a, b in zip(cuts, cuts[1:])):
        cuts = [0, *range(spacing, end - spacing // 2, spacing), end]
        return cuts, "fixed_cadence"
    return cuts, "supplied_anchors"


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def inspect(probe, file):
    return json.loads(subprocess.check_output(
        [probe, "-v", "error", "-show_streams", "-show_format", "-of", "json", str(file)],
        timeout=30))


def render(ff, probe, audio, images, start, duration, cuts, out, width, height, variant):
    if out.exists():
        raise FileExistsError(out)
    with tempfile.TemporaryDirectory(dir=out.parent) as temp:
        target = Path(temp) / "render.mp4"
        args = [ff, "-v", "error", "-y", "-nostdin"]
        filters = []
        for i, (a, b) in enumerate(zip(cuts, cuts[1:])):
            args += ["-i", str(images[i % len(images)])]
            frames = b - a
            # One decoded still per scene; zoompan emits the exact frame count.
            # Alternate direction in Club Motion, keep other templates restrained.
            amplitude = {"editorial": .045, "club-motion": .12, "extended-discovery": .075}[variant]
            phase = f"on/{max(1, frames-1)}"
            if variant == "club-motion" and i % 2:
                phase = f"(1-{phase})"
            zoom = f"1+{amplitude}*{phase}"
            filters.append(f"[{i}:v]scale={width*2}:{height*2}:force_original_aspect_ratio=increase,"
                           f"crop={width*2}:{height*2},setsar=1,"
                           f"zoompan=z='{zoom}':x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':"
                           f"d={frames}:s={width}x{height}:fps={FPS},"
                           f"trim=end_frame={frames},setpts=PTS-STARTPTS[v{i}]")
        n = len(filters)
        graph = ";".join(filters) + ";" + "".join(f"[v{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=0[v]"
        args += ["-ss", str(start), "-i", str(audio), "-filter_complex_threads", "1",
                 "-filter_complex", graph, "-map", "[v]", "-map", f"{n}:a:0", "-t", str(duration),
                 "-c:v", "libx264", "-threads", "2", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
                 "-c:a", "aac", "-movflags", "+faststart", str(target)]
        subprocess.run(args, check=True, timeout=420)
        meta = inspect(probe, target)
        streams = {s["codec_type"]: s for s in meta["streams"]}
        if len(meta["streams"]) != 2 or set(streams) != {"video", "audio"}:
            raise RuntimeError("Unexpected output streams")
        v, a = streams["video"], streams["audio"]
        if (v["width"], v["height"], v["codec_name"], a["codec_name"]) != (width, height, "h264", "aac"):
            raise RuntimeError("Unexpected export format")
        if any(abs(float(s["duration"]) - duration) > .12 for s in (v, a)):
            raise RuntimeError("Output duration mismatch")
        if out.exists():
            raise FileExistsError(out)
        target.rename(out)
    return {"bytes": out.stat().st_size, "sha256": digest(out), "duration_seconds": duration}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ffmpeg", default="ffmpeg")
    parser.add_argument("--ffprobe", default="ffprobe")
    parser.add_argument("--audio", type=Path, required=True, help="Local authorized audio file")
    parser.add_argument("--images", type=Path, nargs=3, required=True, help="Three authorized local still images")
    parser.add_argument("--beats", type=Path, required=True, help="JSON array of supplied beat times in seconds; [] for fallback")
    parser.add_argument("--output", type=Path, required=True, help="New, unused output directory")
    parser.add_argument("--variant", choices=[v[0] for v in VARIANTS], required=True)
    parser.add_argument("--start", type=float, default=0, help="Base source start in seconds")
    parser.add_argument("--profile", choices=PROFILES, default="preview")
    args = parser.parse_args()
    width, height = PROFILES[args.profile]
    audio = args.audio.resolve(strict=True)
    images = [p.resolve(strict=True) for p in args.images]
    if not all(p.is_file() for p in [audio, *images]) or len(set(images)) != 3:
        raise ValueError("Expected distinct local image files and one audio file")
    if args.beats.stat().st_size > 512000:
        raise ValueError("Beat file too large")
    beats = json.loads(args.beats.read_text())
    if not isinstance(beats, list) or any(type(b) not in (int, float) for b in beats):
        raise ValueError("Expected numeric beat list")
    name, duration, offset, order, spacing = next(v for v in VARIANTS if v[0] == args.variant)
    start = args.start + offset
    cuts, provenance = plan(start, duration, beats, spacing)
    source = inspect(args.ffprobe, audio)
    audio_duration = next((s.get("duration") for s in source["streams"] if s["codec_type"] == "audio"), None)
    if audio_duration is None or float(audio_duration) < start + duration:
        raise ValueError("Audio window exceeds source stream")
    source_hash = digest(audio)
    source_images = [images[i] for i in order]
    image_hashes = [digest(p) for p in source_images]
    args.output.mkdir(parents=True, exist_ok=False)
    result = render(args.ffmpeg, args.ffprobe, audio, source_images, start, duration, cuts,
                    args.output / "video.mp4", width, height, name)
    if digest(audio) != source_hash or [digest(p) for p in source_images] != image_hashes:
        (args.output / "video.mp4").unlink()
        raise RuntimeError("Source changed during render")
    result.update(variant=name, start_seconds=start, fps=FPS, width=width, height=height, profile=args.profile, motion="center_zoom_v1",
                  cuts_frames=cuts, grid_source=provenance, audio_sha256=source_hash, images_sha256=image_hashes)
    (args.output / "manifest.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result))


if __name__ == "__main__":
    main()

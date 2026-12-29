"""tv: from a song and a cover to finished videos."""
from __future__ import annotations

import argparse
import json
import runpy
import shutil
import sys
from pathlib import Path

from . import audio, output
from .project import Project, ProjectError
from .renderer import Renderer, middle_beats

TEMPLATE = Path(__file__).resolve().parent.parent / "template"


def spans(text: str) -> list[tuple[float, float]]:
    """'48:64,208:224' -> beat ranges."""
    out = [tuple(float(x) for x in part.split(":")) for part in text.split(",")]
    if any(len(s) != 2 for s in out):
        raise argparse.ArgumentTypeError("write beat ranges as 48:64,208:224")
    return out


def new(a) -> None:
    root = Path(a.project)
    if root.exists():
        raise ProjectError(f"{root} already exists")
    shutil.copytree(TEMPLATE, root, ignore=shutil.ignore_patterns("__pycache__"))
    (root / "inputs").mkdir(exist_ok=True)
    facts = {"title": a.title, "artist": "Atlas Irwin", "bpm": None, "beat0": None, "fps": 24}
    for key, stem in (("audio", "song"), ("cover", "cover")):
        source = Path(getattr(a, key))
        target = root / "inputs" / f"{stem}{source.suffix.lower()}"
        shutil.copyfile(source, target)
        facts[key] = str(target.relative_to(root))
    (root / "song.json").write_text(json.dumps(facts, indent=2, ensure_ascii=False) + "\n", "utf-8")
    print(f"created {root}; next: tv analyze {root}")


def analyze(a) -> None:
    import numpy as np

    p = Project(a.project)
    audio.decode(p.input("audio"), p.wav)
    print("measuring tempo")
    found = audio.tempo(p.wav)
    bpm = p.facts.get("bpm") or found["bpm"]
    beat0 = p.facts.get("beat0") if p.facts.get("beat0") is not None else found["phase"]
    print("finding the structure")
    shape = audio.structure(p.wav, bpm, beat0)
    print("extracting the signals shaders react to")
    np.savez(p.features_path, **audio.features(p.wav, int(p.facts.get("fps", 24))))
    (p.build / "analysis.json").write_text(json.dumps({"tempo": found, **shape}, indent=1))

    print(f"\nmeasured {found['bpm']:.2f} bpm, first beat at {found['phase']:.3f} s")
    late = [d["late_ms"] for d in found["drift"]]
    if late and max(late) - min(late) > 40:  # about one frame
        print(f"  the grid drifts between {min(late)} and {max(late)} ms; consider a warp in song.json:")
        print("  " + json.dumps([[d["from"] + 10 for d in found["drift"]], [d["late_ms"] / 1000 for d in found["drift"]]]))
    print(f"using bpm {bpm}, beat0 {beat0}")
    votes = shape["downbeat_votes"]
    best = votes.index(max(votes))
    if best and max(votes) > 1.2 * votes[0]:
        print(f"  sections seem to start {best} beats after beat0 (votes {votes}); "
              f"beat0 {beat0 + best * 60 / bpm:.3f} would make beat 0 a downbeat")
    print("biggest changes, as beats (size):")
    for name, picks in shape["changes"].items():
        print(f"  {name:4s} " + "  ".join(f"{k}({v})" for k, v in picks))
    print("energy per bar, bass then treble:")
    for bar in shape["bars"]:
        print(f"  {bar['beat']:4d} {beat0 + bar['beat'] * 60 / bpm:6.1f}s "
              f"{'#' * min(30, round(bar['low'] * 15)):30s} {'.' * min(30, round(bar['high'] * 15))}")
    if p.facts.get("bpm") is None or p.facts.get("beat0") is None:
        p.facts.update(bpm=bpm, beat0=beat0)
        (p.root / "song.json").write_text(json.dumps(p.facts, indent=2, ensure_ascii=False) + "\n", "utf-8")
        print("wrote bpm and beat0 to song.json")


def prepare(a) -> None:
    """Runs the project's prepare.py, which gets COVER and LAYERS (an output folder)."""
    p = Project(a.project)
    script = p.root / "prepare.py"
    if not script.is_file():
        raise ProjectError("this project has no prepare.py")
    shutil.rmtree(p.layers, ignore_errors=True)
    p.layers.mkdir(parents=True)
    sys.path.insert(0, str(p.root))
    runpy.run_path(str(script), {"COVER": p.input("cover"), "LAYERS": p.layers}, run_name="__main__")
    print(f"layers in {p.layers}: " + ", ".join(sorted(x.name for x in p.layers.iterdir())))


def write(path: Path, picture) -> None:
    import cv2

    path.parent.mkdir(parents=True, exist_ok=True)
    if not cv2.imwrite(str(path), picture):
        raise ProjectError(f"could not write {path}")
    print(path)


def sheet(a) -> None:
    p = Project(a.project)
    cut = p.cut(a.cut)
    r = Renderer(p.look(cut), p.features, a.size / min(cut.width, cut.height))
    beats = [float(b) for b in a.beats.split(",")] if a.beats else middle_beats(cut, p.song)
    write(a.out or p.build / f"{cut.name}-sheet.png", output.sheet(r, beats, a.columns))


def still(a) -> None:
    p = Project(a.project)
    r = Renderer(p.look(p.cut(a.cut)), p.features)
    write(a.out or p.build / f"{a.cut}-{a.beat:g}.png", r.frame(p.song.frame(a.beat))[..., ::-1])


def preview(a) -> None:
    p = Project(a.project)
    cut, (lo, hi) = p.cut(a.cut), a.beats[0]
    folder = p.build / "preview" / cut.name
    silent = output.render(p, cut, scale=a.size / min(cut.width, cut.height), supersample=1, span=(lo, hi), folder=folder)
    start = max(cut.frame_range(p.song)[0], p.song.frame(lo)) / p.song.fps
    target = a.out or p.build / f"{cut.name}-{lo:g}-{hi:g}.mp4"
    lead = ["-ss", f"{start:.6f}"]
    output.ffmpeg("-i", silent, *lead, "-i", p.input("audio"), "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy",
                  "-c:a", "aac", "-shortest", "-movflags", "+faststart", target)
    print(target)


def names(p: Project, wanted: str) -> list[str]:
    return list(p.cuts) if wanted == "all" else [p.cut(wanted).name]


def render(a) -> None:
    p = Project(a.project)
    for name in names(p, a.cut):
        output.render(p, p.cut(name), redo=a.redo, keep=a.keep)


def deliver(a) -> None:
    p = Project(a.project)
    for name in names(p, a.cut):
        output.deliver(p, p.cut(name), a.out, a.audio)


def main() -> None:
    top = argparse.ArgumentParser(prog="tv", description=__doc__)
    sub = top.add_subparsers(required=True, metavar="command")

    def command(run, text: str, cut: bool = False):
        c = sub.add_parser(run.__name__, help=text, description=text)
        c.add_argument("project", help="project folder")
        if cut:
            c.add_argument("cut", help="cut name from video.py" + (", or all" if cut == "all" else ""))
        c.set_defaults(run=run)
        return c

    c = command(new, "start a project from a song and a cover")
    c.add_argument("--title", required=True)
    c.add_argument("--audio", required=True)
    c.add_argument("--cover", required=True)
    command(analyze, "tempo, structure and per-frame audio signals")
    command(prepare, "cut the cover into layers with the project's prepare.py")
    c = command(sheet, "contact sheet, by default the middle of every shot", cut=True)
    c.add_argument("--beats", help="for example 0,16,31.5")
    c.add_argument("--columns", type=int, default=4)
    c.add_argument("--size", type=int, default=360, help="short side of each tile in pixels")
    c.add_argument("--out", type=Path)
    c = command(still, "one full-quality frame", cut=True)
    c.add_argument("beat", type=float)
    c.add_argument("--out", type=Path)
    c = command(preview, "quick low-resolution clip with sound, to judge motion", cut=True)
    c.add_argument("beats", type=spans, help="for example 48:64")
    c.add_argument("--size", type=int, default=360)
    c.add_argument("--out", type=Path)
    c = command(render, "render at full quality; run again to continue after an interruption", cut="all")
    c.add_argument("--redo", type=spans, help="after a contained change, redo only these beats, for example 48:64,208:224")
    c.add_argument("--keep", action="store_true", help="after a change, keep finished pieces and only fill the missing ones")
    c = command(deliver, "best-quality and phone files with sound, checked", cut="all")
    c.add_argument("--out", type=Path, required=True)
    c.add_argument("--audio", type=Path, help="swap in another file of the same mix, such as the final WAV; no re-render")
    a = top.parse_args()
    try:
        a.run(a)
    except ProjectError as e:
        sys.exit(f"error: {e}")

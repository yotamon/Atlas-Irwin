"""tv: from a song and a cover to finished videos."""
from __future__ import annotations

import argparse
import json
import runpy
import shutil
import sys
from pathlib import Path

from . import audio, output
from . import plan as planning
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


def analysis(p: Project) -> dict:
    path = p.build / "analysis.json"
    if not path.is_file():
        raise ProjectError(f"run `tv analyze {p.root}` first")
    return json.loads(path.read_text())


def look_file(p: Project) -> dict:
    path = p.root / "look.json"
    return json.loads(path.read_text("utf-8")) if path.is_file() else {}


def brief(a) -> None:
    """Writes brief.md: what the song does, what the cover offers, and directions nobody has used yet."""
    import cv2

    from atlas import cover, looks

    p = Project(a.project)
    target = p.root / "brief.md"
    if target.exists() and not a.force:
        raise ProjectError(f"{target} exists; --force replaces it")
    beat = p.song.beat_seconds
    parts = planning.sections(analysis(p)["bars"])
    plan = planning.as_dict(parts, beat)
    clock = lambda b: f"{int(p.song.seconds(b) // 60)}:{max(p.song.seconds(b), 0) % 60:04.1f}"  # noqa: E731
    picture = cv2.imread(str(p.input("cover")))
    try:
        x, y, w, h = cover.layout(picture).art
        art, framed = picture[y:y + h, x:x + w], "house layout found: `atlas.cover.layout` gives the art and both lines of lettering"
    except ValueError as e:
        art, framed = picture, str(e)
    earlier = [e for e in looks.load() if e["name"] != p.slug]
    starts = [f"{b} ({k})" if i == 0 or plan["shots"][i - 1][1] != k else str(b) for i, (b, k) in enumerate(plan["shots"])]
    lines = [f"# {p.song.title}: video brief", "",
             "Fill in the idea before writing any code. Read `atlas/STYLE.md` first.", "",
             "## The idea", "", "One sentence: ", "", "Why it belongs to this song and no other: ", "",
             "What the viewer remembers a day later: ", "",
             "## The song", "", f"{p.song.bpm:g} bpm, {clock(p.song.beat(p.song.duration))} long.", "",
             "| Beats | Time | Part | Bass | Treble |", "| --- | --- | --- | --- | --- |"]
    lines += [f"| {s.start} to {s.end} | {clock(s.start)} | {s.kind} | {s.bass:.2f} | {s.treble:.2f} |" for s in parts]
    lines += ["", "Best stretches for the Reel:", ""]
    lines += [f"- beats {w['start']} to {w['end']} ({w['seconds']} s), drop at {w['drop']}" for w in plan["reels"][:3]] or ["- no clear drop; choose by ear"]
    lines += ["", "First pass at the shot starts: " + ", ".join(starts), "",
              "## The cover", "", framed + ".", "",
              "Inks, by area: " + ", ".join(f"#{c} ({s:.0%})" for c, s in cover.inks(art)), "",
              "## Looks already used", ""]
    lines += [f"- **{e['title']}**: {e['idea']} ({', '.join(e['axes'].values())})" for e in earlier] or ["- none"]
    lines += ["", "## Directions far from all of them", "",
              "Starting points, not orders. The song and the cover decide; swap any choice that does not fit.", ""]
    for i, c in enumerate(looks.suggest(earlier, p.song.title), 1):
        lines += [f"{i}. " + "; ".join(f"{k}: **{v}** ({looks.AXES[k][v]})" for k, v in c.items())]
    target.write_text("\n".join(lines) + "\n", "utf-8")
    print(target)


def review(a) -> None:
    """Exit code 1 when something must be fixed."""
    from atlas import looks
    from atlas.review import review as watch

    p = Project(a.project)
    chosen = look_file(p)
    failed = False
    for name in names(p, a.cut):
        print(f"watching {name}")
        findings, sign = watch(p, p.cut(name), analysis(p), chosen.get("axes", {}))
        for f in findings:
            print(f"  {f.level:4s} {f.text}")
        failed |= any(f.level == "fix" for f in findings)
        if a.remember and name == "full":
            if not chosen.get("idea") or set(chosen.get("axes", {})) != set(looks.AXES):
                raise ProjectError("look.json needs an idea and a choice for each of: " + ", ".join(looks.AXES))
            print("remembered in", looks.remember(p.slug, p.song.title, chosen["idea"], chosen["axes"], sign, a.released))
    sys.exit(1 if failed else 0)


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
    if a.zones:
        from atlas.review import safe_zones

        plain = r.frame
        r.frame = lambda n: safe_zones(plain(n)[..., ::-1])[..., ::-1]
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
        cut = p.cut(name)
        big = dict(**output.uhd_settings(cut), folder=p.build / "cuts" / f"{name}-4k") if a.uhd else {}
        output.render(p, cut, redo=a.redo, keep=a.keep, **big)


def deliver(a) -> None:
    p = Project(a.project)
    for name in names(p, a.cut):
        output.deliver(p, p.cut(name), a.out, a.audio, uhd=a.uhd)


def canvas(a) -> None:
    p = Project(a.project)
    print(output.canvas(p, p.cut(a.cut), a.beat, a.out or p.build / "canvas.mp4", a.seconds))


def thumbnail(a) -> None:
    p = Project(a.project)
    picture = Renderer(p.look(p.cut(a.cut)), p.features).frame(p.song.frame(a.beat))[..., ::-1]
    print(output.thumbnail(picture, a.out or p.build / "thumbnail.jpg"))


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
    c = command(brief, "brief.md: song structure, cover inks, used looks and unused directions")
    c.add_argument("--force", action="store_true")
    command(prepare, "cut the cover into layers with the project's prepare.py")
    c = command(sheet, "contact sheet, by default the middle of every shot", cut=True)
    c.add_argument("--beats", help="for example 0,16,31.5")
    c.add_argument("--columns", type=int, default=4)
    c.add_argument("--zones", action="store_true", help="shade what Instagram covers in a vertical video")
    c.add_argument("--size", type=int, default=360, help="short side of each tile in pixels")
    c.add_argument("--out", type=Path)
    c = command(still, "one full-quality frame", cut=True)
    c.add_argument("beat", type=float)
    c.add_argument("--out", type=Path)
    c = command(preview, "quick low-resolution clip with sound, to judge motion", cut=True)
    c.add_argument("beats", type=spans, help="for example 48:64")
    c.add_argument("--size", type=int, default=360)
    c.add_argument("--out", type=Path)
    c = command(review, "watch the whole cut and report flaws and likeness to earlier videos", cut="all")
    c.add_argument("--remember", action="store_true", help="add the full cut to the memory of looks, once approved")
    c.add_argument("--released", action="store_true", help="with --remember: the song is out, so store it in this public repository")
    c = command(render, "render at full quality; run again to continue after an interruption", cut="all")
    c.add_argument("--redo", type=spans, help="after a contained change, redo only these beats, for example 48:64,208:224")
    c.add_argument("--keep", action="store_true", help="after a change, keep finished pieces and only fill the missing ones")
    c = command(deliver, "best-quality and phone files with sound, checked", cut="all")
    c.add_argument("--out", type=Path, required=True)
    c.add_argument("--audio", type=Path, help="swap in another file of the same mix, such as the final WAV; no re-render")
    for run in (render, deliver):
        sub.choices[run.__name__].add_argument("--uhd", action="store_true", help="the 4K master for YouTube, 3840x2160")
    c = command(canvas, "a silent seamless loop for Spotify Canvas, from a vertical cut", cut=True)
    c.add_argument("beat", type=float, help="where it starts")
    c.add_argument("--seconds", type=float, default=7.5, help="3 to 8")
    c.add_argument("--out", type=Path)
    c = command(thumbnail, "a YouTube thumbnail from a wide cut", cut=True)
    c.add_argument("beat", type=float)
    c.add_argument("--out", type=Path)
    a = top.parse_args()
    try:
        a.run(a)
    except ProjectError as e:
        sys.exit(f"error: {e}")

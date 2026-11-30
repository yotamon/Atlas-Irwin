#!/usr/bin/env python3
"""Zero-paid-provider storyboard production. Python 3 + FFmpeg + curl.
Run generation only with explicit --allow-remote-artwork. Audio stays local.
"""
import argparse
import hashlib
import uuid
import json
import math
import os
import subprocess
import tempfile
import urllib.parse
import urllib.request
from pathlib import Path

BASE = "https://zerogpu-aoti-wan2-2-fp8da-aoti-faster.hf.space"
NEGATIVE = "photorealistic, glossy CGI, new lettering, random objects, distorted illustration, rapid flashes, blurry, camera shake"
FPS = 24
PROFILES = {"reel": (1080, 1920), "wide": (1920, 1080), "preview": (540, 960)}


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def probe(path, ffprobe):
    return json.loads(subprocess.check_output([ffprobe, "-v", "error", "-show_format",
                                                "-show_streams", "-of", "json", str(path)], timeout=30))


def duration(path, ffprobe, stream_type):
    data = probe(path, ffprobe)
    stream = next(s for s in data["streams"] if s["codec_type"] == stream_type)
    value = float(stream.get("duration") or data["format"]["duration"])
    if not math.isfinite(value) or value <= 0:
        raise ValueError(f"Invalid {stream_type} duration: {path}")
    return value


def local_file(root, name):
    path = (root / name).resolve(strict=True)
    if not path.is_relative_to(root) or not path.is_file():
        raise ValueError("Inputs must be local files inside the project directory")
    return path


def load(project):
    project = project.resolve(strict=True)
    root = project.parent
    data = json.loads(project.read_text())
    if not 1 <= len(data["shots"]) <= 64:
        raise ValueError("Expected 1–64 shots")
    bpm, start = float(data["bpm"]), float(data["audio_start"])
    if not (math.isfinite(bpm) and 40 <= bpm <= 240 and math.isfinite(start) and start >= 0):
        raise ValueError("Invalid tempo or source start")
    ids = set()
    for shot in data["shots"]:
        name = shot["id"]
        if not name or not name.isascii() or not all(c.isalnum() or c in "-_" for c in name) or name in ids:
            raise ValueError("Invalid or duplicate shot id")
        ids.add(name)
        if type(shot["beats"]) is not int or not 1 <= shot["beats"] <= 32:
            raise ValueError("Invalid beat count")
        if shot["kind"] not in ("wan", "clip", "cover"):
            raise ValueError("Invalid shot kind")
        local_file(root, shot["source"])
    return root, data


def write_json(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2) + "\n")
    tmp.replace(path)


def safe_remote(url):
    p = urllib.parse.urlsplit(url)
    if p.scheme != "https" or p.netloc != urllib.parse.urlsplit(BASE).netloc:
        raise ValueError("Unexpected provider result URL")
    return url


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise RuntimeError("Unexpected redirect; credential forwarding refused")


def authenticated_token():
    """Use only the operator's separately authorized local credential."""
    token = os.environ.get("HF_TOKEN", "").strip()
    if not token:
        path = Path(os.environ.get("HF_TOKEN_PATH",
                    str(Path(os.environ.get("HF_HOME", str(Path.home()/".cache/huggingface")))/"token")))
        if path.is_file():
            token = path.read_text().strip()
    if not token:
        raise RuntimeError("No local HF login; use hf auth login in a private terminal")
    if not token.startswith("hf_") or any(c.isspace() for c in token):
        raise RuntimeError("Invalid local HF credential")
    opener = urllib.request.build_opener(NoRedirect())
    request = urllib.request.Request("https://huggingface.co/api/whoami-v2",
                                    headers={"Authorization":"Bearer "+token})
    with opener.open(request,timeout=20) as resp:
        account = json.load(resp)
    # Fail closed: no automatic use of paid accounts or organizations.
    if account.get("type") != "user" or account.get("isPro") is not False or account.get("orgs") != []:
        raise RuntimeError("Zero-budget mode requires a verified free personal account without organizations")
    return token


def provider_request(url, token=None, data=None, content_type=None, timeout=30):
    safe_remote(url)
    headers = {"Authorization":"Bearer "+token} if token else {}
    if content_type:
        headers["Content-Type"] = content_type
    request = urllib.request.Request(url, data=data, headers=headers)
    return urllib.request.build_opener(NoRedirect()).open(request, timeout=timeout)


def upload_artwork(source, token):
    # No credential in argv, logs, receipts, or manifest. Fixed upload name.
    boundary = uuid.uuid4().hex
    ext = source.suffix.lower()
    mime = {".png":"image/png",".jpg":"image/jpeg",".jpeg":"image/jpeg",".webp":"image/webp"}[ext]
    prefix = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"files\"; "
              f"filename=\"artwork{ext}\"\r\nContent-Type: {mime}\r\n\r\n").encode()
    payload = prefix + source.read_bytes() + f"\r\n--{boundary}--\r\n".encode()
    with provider_request(BASE+"/gradio_api/upload",token,payload,
                          "multipart/form-data; boundary="+boundary,40) as resp:
        return json.load(resp)[0]


def status(root, data):
    for shot in data["shots"]:
        if shot["kind"] != "wan":
            print(shot["id"], "local_input")
            continue
        source = local_file(root,shot["source"])
        params = dict(provider=BASE, source_sha256=digest(source), prompt=shot["prompt"],
                      negative=NEGATIVE, seed=int(shot.get("seed",42)),
                      seconds=float(shot.get("seconds",4)), steps=6)
        key = hashlib.sha256(json.dumps(params,sort_keys=True).encode()).hexdigest()
        target = root/".wan-cache"/f"{key}.mp4"
        receipt = target.with_suffix(".json")
        record = json.loads(receipt.read_text()) if receipt.is_file() else {}
        state = record.get("state","pending")
        if state == "complete" and (not target.is_file() or record.get("sha256") != digest(target)):
            state = "invalid_cache"
        print(shot["id"], state)


def generate(root, data, ffprobe, max_new, token=None, retry_quota=False):
    cache = root / ".wan-cache"
    cache.mkdir(exist_ok=True)
    created = 0
    for shot in data["shots"]:
        if shot["kind"] != "wan":
            continue
        source = local_file(root, shot["source"])
        prompt = shot["prompt"]
        if not isinstance(prompt, str) or not 1 <= len(prompt) <= 3000:
            raise ValueError("Invalid prompt")
        seed = int(shot.get("seed", 42))
        seconds = float(shot.get("seconds", 4))
        if not 0.5 <= seconds <= 5 or not 0 <= seed <= 2147483647:
            raise ValueError("Invalid generation settings")
        params = dict(provider=BASE, source_sha256=digest(source), prompt=prompt,
                      negative=NEGATIVE, seed=seed, seconds=seconds, steps=6)
        key = hashlib.sha256(json.dumps(params, sort_keys=True).encode()).hexdigest()
        target, receipt = cache / f"{key}.mp4", cache / f"{key}.json"
        if target.exists() and receipt.exists():
            if json.loads(receipt.read_text()).get("sha256") == digest(target):
                duration(target, ffprobe, "video")
                print(f"CACHE {shot['id']} {target.name}", flush=True)
                continue
        if receipt.exists():
            previous = json.loads(receipt.read_text())
            if not (retry_quota and previous.get("state") == "quota_rejected" and not target.exists()):
                raise RuntimeError(f"Unresolved prior generation for {shot['id']}; inspect receipt, do not auto-resubmit")
            archived = receipt.with_name(receipt.stem+".rejected-"+uuid.uuid4().hex+".json")
            receipt.replace(archived)
        if created >= max_new:
            raise RuntimeError("New generation limit reached; resume explicitly")
        if source.suffix.lower() not in (".png", ".jpg", ".jpeg", ".webp"):
            raise ValueError("Only still artwork may be uploaded")
        if source.stat().st_size > 10_000_000:
            raise ValueError("Artwork exceeds upload limit")
        created += 1
        uploaded = upload_artwork(source, token)
        payload = [{"path": uploaded, "meta": {"_type":"gradio.FileData"}}, prompt, 6, NEGATIVE,
                   seconds, 1, 1, seed, False]
        # Persist submission intent BEFORE POST: a timeout is not permission to retry.
        write_json(receipt, {**params, "state": "submitting"})
        with provider_request(BASE+"/gradio_api/call/generate_video",token,
                              json.dumps({"data":payload}).encode(),"application/json",30) as resp:
            event_id = json.load(resp)["event_id"]
        if not isinstance(event_id, str) or not event_id.isalnum():
            raise ValueError("Unexpected event id")
        write_json(receipt, {**params, "state":"submitted", "event_id":event_id})
        event = None
        with provider_request(BASE+"/gradio_api/call/generate_video/"+event_id,token,timeout=180) as resp:
            for line in resp:
                line = line.decode().strip()
                if line.startswith("event:"):
                    event = line[6:].strip()
                if line.startswith("data:") and event == "error":
                    # Only explicit provider quota rejection is safe to retry.
                    try:
                        err = json.loads(line[5:])
                    except ValueError:
                        err = {}
                    quota = isinstance(err,dict) and (err.get("title") == "ZeroGPU quota exceeded" or
                            "exceeded your zerogpu" in str(err.get("error","")).lower())
                    write_json(receipt,{**params,"event_id":event_id,
                                        "state":"quota_rejected" if quota else "provider_error"})
                    raise RuntimeError("ZeroGPU quota exhausted; stop and resume after reset" if quota else
                                       "Free Space failed; no paid fallback")
                if line.startswith("data:") and event == "complete":
                    result = json.loads(line[5:])
                    url = safe_remote(result[0]["url"])
                    partial = target.with_suffix(".partial.mp4")
                    with provider_request(url,token,timeout=60) as download, partial.open("wb") as out:
                        size = 0
                        for chunk in iter(lambda: download.read(1024*1024),b""):
                            size += len(chunk)
                            if size > 50_000_000:
                                raise RuntimeError("Provider output too large")
                            out.write(chunk)
                    seconds_actual = duration(partial, ffprobe, "video")
                    partial.replace(target)
                    write_json(receipt, {**params, "state":"complete","event_id":event_id,
                                         "sha256":digest(target),"duration":seconds_actual})
                    print(f"GENERATED {shot['id']} {seconds_actual:.3f}s {target}", flush=True)
                    break
            else:
                raise RuntimeError("No complete result; keep receipt, do not auto-resubmit")


def resolved_clip(root, shot):
    if shot["kind"] != "wan":
        return local_file(root, shot["source"])
    source = local_file(root, shot["source"])
    params = dict(provider=BASE, source_sha256=digest(source), prompt=shot["prompt"],
                  negative=NEGATIVE, seed=int(shot.get("seed",42)), seconds=float(shot.get("seconds",4)), steps=6)
    key = hashlib.sha256(json.dumps(params, sort_keys=True).encode()).hexdigest()
    target = root / ".wan-cache" / f"{key}.mp4"
    receipt = target.with_suffix(".json")
    if not target.is_file() or not receipt.is_file() or json.loads(receipt.read_text()).get("sha256") != digest(target):
        raise RuntimeError(f"Missing verified generation: {shot['id']}")
    return target


def render(root, data, ffmpeg, ffprobe, profile, silent=False):
    width, height = PROFILES[profile]
    start, bpm = float(data["audio_start"]), float(data["bpm"])
    frames, total = [], 0
    for shot in data["shots"]:
        next_total = total + shot["beats"]
        frames.append(round(next_total*60*FPS/bpm)-round(total*60*FPS/bpm))
        total = next_total
    secs = sum(frames)/FPS
    audio = None if silent else local_file(root, data["audio"])
    if audio and duration(audio, ffprobe, "audio") + 0.01 < start+secs:
        raise ValueError("Source audio window too short")
    sources = [resolved_clip(root,s) for s in data["shots"]]
    outdir = root / "exports"
    outdir.mkdir(exist_ok=True)
    output = outdir / f"{profile}{'-silent' if silent else ''}.mp4"
    if output.exists():
        raise FileExistsError(output)
    records = []
    with tempfile.TemporaryDirectory(dir=outdir) as tmp:
        tmp = Path(tmp)
        segments=[]
        for i,(shot, source, n) in enumerate(zip(data["shots"], sources, frames)):
            length=n/FPS
            segment=tmp/f"{i:03}.mp4"
            # Contain the cover; scenes fill the frame. Never stretch art.
            fit = "decrease" if shot["kind"]=="cover" else "increase"
            transform = f"scale={width}:{height}:force_original_aspect_ratio={fit}"
            transform += (f",pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color=0x141414"
                          if fit=="decrease" else f",crop={width}:{height}")
            if shot["kind"]=="cover":
                args=["-loop","1","-framerate",str(FPS),"-i",str(source)]
                rate="fps=24"
            else:
                clip_duration=duration(source,ffprobe,"video")
                ratio=length/clip_duration
                if not 0.55<=ratio<=1.55:
                    raise ValueError(f"Shot {shot['id']} needs a new length, not an extreme speed change")
                args=["-i",str(source)]
                rate=f"setpts={ratio:.8f}*PTS,fps=24,tpad=stop_mode=clone:stop_duration=0.15"
            subprocess.run([ffmpeg,"-v","error","-nostdin","-y",*args,"-an","-vf",
                            f"{rate},{transform},setsar=1,format=yuv420p","-frames:v",str(n),
                            "-c:v","libx264","-preset","veryfast","-crf","18","-threads","2",str(segment)],
                           check=True,timeout=180)
            segments.append(segment)
            records.append(dict(id=shot["id"],kind=shot["kind"],frames=n,sha256=digest(source)))
        listing=tmp/"segments.txt"
        listing.write_text("".join(f"file '{p.name}'\n" for p in segments))
        target=tmp/"final.mp4"
        cmd=[ffmpeg,"-v","error","-nostdin","-y","-f","concat","-safe","1","-i",str(listing)]
        if audio:
            cmd+=["-ss",str(start),"-i",str(audio),"-map","0:v:0","-map","1:a:0","-c:a","aac","-b:a","256k"]
        else:
            cmd+=["-map","0:v:0","-an"]
        cmd+=["-c:v","copy","-t",str(secs),"-movflags","+faststart",str(target)]
        subprocess.run(cmd,check=True,timeout=120)
        actual=probe(target,ffprobe)
        video=next(s for s in actual["streams"] if s["codec_type"]=="video")
        if (video["width"],video["height"])!=(width,height) or abs(float(video["duration"])-secs)>0.12:
            raise RuntimeError("Export timing or dimensions mismatch")
        if audio and abs(duration(target,ffprobe,"audio")-secs)>0.12:
            raise RuntimeError("Audio duration mismatch")
        target.replace(output)
    write_json(output.with_suffix(".json"),dict(profile=profile,fps=FPS,bpm=bpm,
               timing="operator-supplied tempo and audio start; not detected downbeats",start=start,
               duration=secs,shots=records,sha256=digest(output),audio_sha256=digest(audio) if audio else None))
    print(output,flush=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("generate","render","status"))
    parser.add_argument("project",type=Path)
    parser.add_argument("--ffmpeg",default="ffmpeg")
    parser.add_argument("--ffprobe",default="ffprobe")
    parser.add_argument("--profile",choices=PROFILES,default="reel")
    parser.add_argument("--allow-remote-artwork",action="store_true")
    parser.add_argument("--max-new",type=int,default=1,choices=range(1,5))
    parser.add_argument("--authenticated",action="store_true",help="Use locally configured free HF account only")
    parser.add_argument("--retry-quota",action="store_true",help="Explicitly retry only a confirmed quota rejection")
    parser.add_argument("--silent",action="store_true",help="Visual-only review; never silently substitutes for missing audio")
    args=parser.parse_args()
    root,data=load(args.project)
    if args.action=="status":
        status(root,data)
    elif args.action=="generate":
        if not args.allow_remote_artwork:
            parser.error("Remote generation uploads the supplied artwork; explicit approval required")
        token = authenticated_token() if args.authenticated else None
        generate(root,data,args.ffprobe,args.max_new,token,args.retry_quota)
    else:
        render(root,data,args.ffmpeg,args.ffprobe,args.profile,args.silent)


if __name__=="__main__":
    main()

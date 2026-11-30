#!/usr/bin/env python3
"""Standalone Linux production worker. No ChatGPT, MCP, or hosted control plane.
One process per queue, persistent job receipts, local source files.
"""
import argparse
import fcntl
import json
import os
import subprocess
import sys
import time
import uuid
from pathlib import Path

PROFILES = ("preview", "reel", "wide")
ENGINE = Path(__file__).with_name("storyboard-video.py")


def write(path, data):
    tmp = path.with_name("." + path.name + "." + uuid.uuid4().hex)
    try:
        with tmp.open("w") as f:
            json.dump(data, f, indent=2)
            f.write("\n")
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
        fd = os.open(path.parent, os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    finally:
        if tmp.exists():
            tmp.unlink()


def project_file(root, name):
    p = (root / name).resolve(strict=True)
    if not p.is_relative_to(root) or not p.is_file():
        raise ValueError("Project must be a file inside the local projects root")
    return p


def execute(args, root, queue, path, job, lock_fd):
    project = project_file(root, job["project"])
    profile = job["profile"]
    if profile not in PROFILES:
        raise ValueError("Invalid export profile")
    if type(job["generate"]) is not bool:
        raise ValueError("Invalid generation flag")
    job.update(state="running", updated=time.time())
    write(path, job)
    common = ["--ffmpeg", args.ffmpeg, "--ffprobe", args.ffprobe]
    base = [sys.executable, str(ENGINE)]
    log = queue / (job["id"] + ".log")
    with log.open("ab") as output:
        if job["generate"]:
            if not args.allow_remote_artwork:
                raise RuntimeError("Worker is configured for offline-only execution")
            command = base + ["generate", str(project), *common, "--allow-remote-artwork", "--max-new", "4"]
            if args.authenticated:
                command.append("--authenticated")
            if job.get("retry_quota"):
                command.append("--retry-quota")
            subprocess.run(command, stdin=subprocess.DEVNULL, stdout=output,
                           stderr=subprocess.STDOUT, check=True, timeout=1800, pass_fds=(lock_fd,))
        # No silent fallback or overwrite. Existing output requires explicit review.
        subprocess.run(base + ["render", str(project), *common, "--profile", profile],
                       stdin=subprocess.DEVNULL, stdout=output, stderr=subprocess.STDOUT,
                       check=True, timeout=3600, pass_fds=(lock_fd,))
    job.update(state="complete", updated=time.time(),
               output=str(project.parent / "exports" / (profile + ".mp4")))
    write(path, job)


def work(args, root, queue):
    # A kernel lock is released automatically if the worker dies.
    with (queue / ".worker.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        for path in sorted(queue.glob("*.json")):
            job = json.loads(path.read_text())
            if job["state"] == "running":
                job.update(state="interrupted", updated=time.time())
                write(path, job)
        while True:
            pending = []
            for path in sorted(queue.glob("*.json")):
                job = json.loads(path.read_text())
                if job["state"] == "queued":
                    pending.append((job["created"], path, job))
            if pending:
                _, path, job = min(pending, key=lambda x: (x[0], str(x[1])))
                try:
                    execute(args, root, queue, path, job, lock.fileno())
                except (ValueError, RuntimeError, OSError, subprocess.SubprocessError) as err:
                    job.update(state="blocked", updated=time.time(), error=type(err).__name__)
                    write(path, job)
                    print(job["id"], "blocked; inspect local log", flush=True)
                else:
                    print(job["id"], "complete", flush=True)
            if args.once:
                break
            if not pending:
                time.sleep(5)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True, help="Persistent local project root")
    parser.add_argument("--ffmpeg", default="ffmpeg")
    parser.add_argument("--ffprobe", default="ffprobe")
    sub = parser.add_subparsers(dest="action", required=True)
    enqueue = sub.add_parser("enqueue")
    enqueue.add_argument("project")
    enqueue.add_argument("--profile", choices=PROFILES, default="reel")
    enqueue.add_argument("--generate", action="store_true", help="Request remote artwork generation")
    sub.add_parser("status")
    resume = sub.add_parser("resume")
    resume.add_argument("id")
    resume.add_argument("--retry-quota", action="store_true", help="Retry only explicit provider quota rejection")
    run = sub.add_parser("run")
    run.add_argument("--once", action="store_true")
    run.add_argument("--allow-remote-artwork", action="store_true")
    run.add_argument("--authenticated", action="store_true")
    args = parser.parse_args()
    root = args.root.resolve(strict=True)
    queue = root / ".production-queue"
    queue.mkdir(mode=0o700, exist_ok=True)
    if args.action == "enqueue":
        p = project_file(root, args.project)
        job_id = uuid.uuid4().hex
        job = dict(id=job_id, project=str(p.relative_to(root)), profile=args.profile,
                   generate=args.generate, state="queued", created=time.time(), updated=time.time())
        write(queue / (job_id + ".json"), job)
        print(job_id)
    elif args.action == "status":
        for path in sorted(queue.glob("*.json")):
            job = json.loads(path.read_text())
            print(job["id"], job["state"], job["project"], job["profile"])
    elif args.action == "resume":
        if len(args.id) != 32 or any(c not in "0123456789abcdef" for c in args.id):
            parser.error("Invalid job id")
        with (queue / ".resume.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            path = queue / (args.id + ".json")
            job = json.loads(path.read_text())
            if job["state"] not in ("blocked", "interrupted"):
                parser.error("Only blocked or interrupted jobs may be resumed")
            job.update(state="queued", updated=time.time(), retry_quota=args.retry_quota)
            write(path, job)
    else:
        if args.authenticated and not args.allow_remote_artwork:
            parser.error("Authenticated mode requires explicit remote artwork permission")
        work(args, root, queue)


if __name__ == "__main__":
    main()

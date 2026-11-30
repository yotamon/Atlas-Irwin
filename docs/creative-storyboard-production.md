# Storyboard-first music video production (operator prototype)

This is the next stage of the existing local creative batch prototype. It is not a production UI or a hosted video-generation service.

## Rules
- Zero paid-provider calls. The only implemented generator is the public Wan 2.2 Gradio Space; availability and free quota are not guaranteed. Stop on quota or service errors. Do not retry an uncertain submission automatically.
- Treat the artist's approved artwork and brand guide as inputs. Use independent compositions with deliberate camera and subject motion, not repeated still-image zooms.
- Keep audio and project manifests local. Only approved stills are sent to the public Space, with an explicit operator flag. Never commit unreleased media to the public repository.
- Keep the original cover as a separate clean final title card. Confirm artwork is suitable for the target crop before rendering.
- Keep generated assets cached and identified by source hash, prompt, seed and settings. Public Space result links may expire; download results during the generation request.
- Do not publish, buy credits, rent GPU compute, or make paid fallbacks automatically.

## Project structure

    track-project/
      project.json
      master.wav
      artwork/
        spark.png
        tunnel.png
        universe.png
        bloom.png
        cover.png
      .wan-cache/     # generated locally; not committed
      exports/        # generated locally; not committed

Example project.json (generic placeholders; choose music start on a downbeat, verify tempo by ear):

    {
      "bpm": 130,
      "audio_start": 0,
      "audio": "master.wav",
      "shots": [
        {"id":"spark","kind":"wan","source":"artwork/spark.png","beats":8,"seconds":4,"seed":117,"prompt":"Animate the approved illustration: an elegant ignition, upward flowing ink ribbons. Keep the printed illustration style."},
        {"id":"tunnel","kind":"wan","source":"artwork/tunnel.png","beats":8,"seconds":4,"seed":218,"prompt":"Forward motion through the illustrated color tunnel; retain the palette and print grain."},
        {"id":"universe","kind":"wan","source":"artwork/universe.png","beats":8,"seconds":4,"seed":219,"prompt":"A slowly rotating illustrated mirrorball with orbiting ribbons and gentle reflections."},
        {"id":"bloom","kind":"wan","source":"artwork/bloom.png","beats":8,"seconds":4,"seed":220,"prompt":"An expanding psychedelic ink bloom with controlled rhythmic motion."},
        {"id":"cover","kind":"cover","source":"artwork/cover.png","beats":8}
      ]
    }

Use Python 3.9+, curl, ffmpeg and ffprobe. A local pre-rendered video can replace a Wan shot with kind "clip" and a local MP4 path. Generation and render are intentionally separate.

    python3 scripts/storyboard-video.py generate track-project/project.json --allow-remote-artwork --max-new 4
    python3 scripts/storyboard-video.py render track-project/project.json --profile preview
    python3 scripts/storyboard-video.py render track-project/project.json --profile reel
    python3 scripts/storyboard-video.py render track-project/project.json --profile wide

On a free-quota failure, preserve completed cache entries and inspect the submission receipt before any operator retry. Do not delete uncertain receipts blindly. A silent preview requires an explicit --silent flag and is not a finished music video. The provided tempo grid does not detect downbeats, and output is not automatically publishable.

## Next implementation stages
1. Local input delivery: owner-authorized asset transfer between Drive, local worker and review surface; never make assets public to solve transfer problems.
2. Actual track analysis and operator-adjustable beat/phrase anchors, excerpt suggestions, per-shot in/out framing.
3. Review generated shots individually, reject visual drift, replace failed shots with approved source assets.
4. Integration with the existing Ensemblis creative-batch domain and UI: manifest, shot state, explicit generation approval, progress, cache, final render, review and export. No database or production deployment changes in this prototype.
5. Acceptance: one real track, four independently generated storyboard shots, original master, clean cover reveal, visual review of actual playback, no paid calls. Then repeat with a second track.

## Standalone worker (no chat runtime)

The queue runner is a Linux process, not an MCP server. Run it directly on Podroid, Docker, or another Linux host. ChatGPT/CartShift may be used for development or remote shell access, but neither is imported, contacted, or required by the worker. The project root and its .production-queue directory must reside on a persistent volume.

From the checkout (with Python 3.9+, ffmpeg and ffprobe on PATH):

    python3 scripts/production-worker.py --root /workspace/production enqueue track-project/project.json --profile preview
    python3 scripts/production-worker.py --root /workspace/production run --once
    python3 scripts/production-worker.py --root /workspace/production status

For approved, free remote generation, enqueue with --generate, then start the worker with run --allow-remote-artwork --authenticated (omit --once to keep polling). Install the official Hugging Face CLI separately and authenticate in the owner's private terminal; its local token is not part of the project or queue. Do not copy the ChatGPT connector credential. The engine's free-account guard is conservative; if identity verification fails, stop. A public Space may still fail or exhaust its quota.

A single worker owns the queue using a local kernel lock. State is written atomically. Interrupted or blocked jobs remain on disk and are not automatically resubmitted. After inspecting the local log and generation receipts, use resume JOB_ID; add --retry-quota only for explicitly recorded quota rejection. Older ambiguous submitted receipts require reconciliation. Existing exports are not overwritten. Use a distinct project directory for each independently approved edit.

Run the worker under the host's own supervisor or a Docker restart policy for automatic startup; this prototype does not install a daemon or change the device startup settings. The enqueue/status CLI is local; an Ensemblis web API, direct private Drive sync, autonomous concept/image generation and automatic recovery of ambiguous provider results are not implemented. The worker currently renders supplied storyboard assets, not a fully autonomous music-to-video studio. Do not expose the queue directory as a public write endpoint.

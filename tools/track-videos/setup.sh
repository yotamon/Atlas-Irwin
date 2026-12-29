#!/usr/bin/env bash
# One-time setup on a fresh Linux machine: system GL + ffmpeg, and a virtualenv in ~/.cache/trackvideo/venv.
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
venv="${TRACKVIDEO_HOME:-$HOME/.cache/trackvideo}/venv"

if ! ldconfig -p | grep -q libEGL.so.1 || ! command -v ffmpeg >/dev/null; then
  sudo=""; [ "$(id -u)" = 0 ] || sudo="sudo"
  $sudo apt-get update -qq || true   # an unrelated broken source must not stop the install
  $sudo apt-get install -y -qq ffmpeg libegl1 libegl-mesa0 libgl1-mesa-dri >/dev/null
fi
[ -x "$venv/bin/python" ] || python3 -m venv "$venv"
"$venv/bin/python" -m pip install -q --disable-pip-version-check -r "$here/requirements.txt" "$@"
"$venv/bin/python" -c "import moderngl; print('renderer:', moderngl.create_context(standalone=True, backend='egl').info['GL_RENDERER'])"
echo "ready: $here/tv --help"

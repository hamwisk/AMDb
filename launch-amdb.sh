#!/bin/sh
set -eu

cd "$(dirname "$0")"
export AMDB_PROFILE_DIR="${AMDB_PROFILE_DIR:-$PWD/.amdb-test}"
amdb_python="${AMDB_PYTHON:-/usr/bin/python3}"

if ! "$amdb_python" -c 'from PyQt5 import QtWidgets; import PIL, requests, send2trash' 2>/dev/null; then
    cat >&2 <<'MESSAGE'
AMDb needs Python 3, PyQt5, Pillow, Requests and Send2Trash.
On Linux Mint, Ubuntu or Debian, run:
  sudo apt install python3-pyqt5 python3-pil python3-requests python3-send2trash

If you installed dependencies in a virtual environment, set AMDB_PYTHON
to that environment's Python executable.
MESSAGE
    exit 1
fi

exec "$amdb_python" AMDb.py

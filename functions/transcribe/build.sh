#!/bin/bash
set -e

python3 - <<'PY'
import hashlib
import io
import platform
import tarfile
from pathlib import Path
from urllib.request import urlopen

version = "8.1.2"
assets = {
    "x86_64": ("x86_64", "0cf7662af710e6e4c947de15cc9ab837b7bf5ed7266be059bd2e7b8365ceae5b"),
    "aarch64": ("arm64", "a13e22cb46136ae452b0fd232e382df4cc0a8fd9b9f3bb3d32f4f948ac73122a"),
}
machine = platform.machine()
if machine not in assets:
    raise SystemExit(f"Unsupported FFmpeg build architecture: {machine}")
architecture, checksum = assets[machine]
package = f"ffmpeg-{version}-audio-encode-{architecture}-linux-gnu"
url = f"https://github.com/acoustid/ffmpeg-build/releases/download/v{version}-1/{package}.tar.gz"
with urlopen(url, timeout=30) as response:
    archive = response.read()
if hashlib.sha256(archive).hexdigest() != checksum:
    raise SystemExit("FFmpeg archive checksum does not match")

binary = Path("ffmpeg")
with tarfile.open(fileobj=io.BytesIO(archive), mode="r:gz") as tar:
    with tar.extractfile(f"{package}/bin/ffmpeg") as executable:
        binary.write_bytes(executable.read())
binary.chmod(0o755)
PY

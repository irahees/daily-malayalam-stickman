"""Zero-cost English narration using the system espeak-ng binary.

No cloud API, API key, or paid TTS credits are used.
"""
from __future__ import annotations
import shutil
import subprocess
from pathlib import Path

def create_english_voice(text: str, destination: Path) -> None:
    if not text.strip():
        raise ValueError("English narration text is empty.")
    binary = shutil.which("espeak-ng")
    if not binary:
        raise RuntimeError("espeak-ng is not installed. Install package 'espeak-ng' in the runner.")
    destination.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [binary, "-v", "en-us", "-s", "158", "-a", "175", "-w", str(destination), text],
        check=True, timeout=180, capture_output=True, text=True,
    )
    if not destination.is_file() or destination.stat().st_size < 1024:
        raise RuntimeError("espeak-ng did not produce a valid English WAV file.")
    # Validate that FFmpeg can decode the generated WAV before it enters the video pipeline.
    probe = shutil.which("ffprobe")
    if probe:
        subprocess.run([probe, "-v", "error", "-show_entries", "format=duration",
                        "-of", "default=noprint_wrappers=1:nokey=1", str(destination)],
                       check=True, capture_output=True, text=True, timeout=30)

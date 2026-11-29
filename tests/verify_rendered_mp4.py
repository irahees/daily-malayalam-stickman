import json
import subprocess
from pathlib import Path

FILES = [
    Path("output/daily_malayalam_stickman.mp4"),
    Path("output/simuli_english.mp4"),
]

for path in FILES:
    if not path.is_file() or path.stat().st_size <= 50_000:
        raise SystemExit(f"Missing or undersized render: {path}")
    result = subprocess.run(
        [
            "ffprobe", "-v", "error", "-show_entries",
            "stream=codec_type,width,height,r_frame_rate", "-of", "json", str(path)
        ],
        check=True, capture_output=True, text=True,
    )
    streams = json.loads(result.stdout)["streams"]
    video = next((item for item in streams if item["codec_type"] == "video"), None)
    audio = next((item for item in streams if item["codec_type"] == "audio"), None)
    if video is None or (video["width"], video["height"], video["r_frame_rate"]) != (1080, 1920, "30/1"):
        raise SystemExit(f"Wrong video format in {path}: {video}")
    if audio is None:
        raise SystemExit(f"Audio stream missing from {path}")
    print(f"{path}: 1080x1920, 30fps, audio present, {path.stat().st_size} bytes")

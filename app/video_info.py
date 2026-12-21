"""Video probing helpers built on ffprobe."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path


class ToolError(RuntimeError):
    """Raised when a required external tool is missing or fails."""


def find_tool(name: str) -> str | None:
    """Find a command on PATH plus common Windows install locations."""
    found = shutil.which(name)
    if found:
        return found
    if name.lower() == "exiftool":
        candidates = [
            Path.home() / "AppData/Local/Programs/ExifTool/ExifTool.exe",
            Path.home() / "AppData/Local/Programs/ExifTool/exiftool.exe",
            Path("C:/Program Files/ExifTool/ExifTool.exe"),
        ]
        for candidate in candidates:
            if candidate.is_file():
                return str(candidate)
    return None


def run_command(command: list[str]) -> subprocess.CompletedProcess[str]:
    try:
        result = subprocess.run(command, capture_output=True, text=True, check=False)
    except OSError as exc:
        raise ToolError(f"Could not start {command[0]}: {exc}") from exc
    if result.returncode != 0:
        detail = result.stderr.strip() or "no error details"
        raise ToolError(f"Command failed ({result.returncode}): {detail}")
    return result


def probe_video(path: Path, ffprobe: str | None = None) -> dict:
    """Return ffprobe JSON for *path* and require at least one video stream."""
    ffprobe = ffprobe or find_tool("ffprobe")
    if not ffprobe:
        raise ToolError("ffprobe was not found. Install FFmpeg and restart the app.")
    if not path.is_file():
        raise ToolError(f"Video file does not exist: {path}")
    result = run_command([
        ffprobe, "-v", "error", "-print_format", "json",
        "-show_format", "-show_streams", str(path),
    ])
    data = json.loads(result.stdout)
    if not any(s.get("codec_type") == "video" for s in data.get("streams", [])):
        raise ToolError("The selected file does not contain a video stream.")
    return data


def duration(info: dict) -> float:
    raw = info.get("format", {}).get("duration")
    if raw is None:
        for stream in info.get("streams", []):
            if stream.get("codec_type") == "video" and stream.get("duration"):
                raw = stream["duration"]
                break
    if raw is None:
        raise ToolError("Could not determine the video duration.")
    return float(raw)


def stream(info: dict, codec_type: str) -> dict | None:
    return next((s for s in info.get("streams", []) if s.get("codec_type") == codec_type), None)


def summary(info: dict) -> dict:
    video = stream(info, "video") or {}
    audio = stream(info, "audio")
    return {
        "duration": duration(info),
        "width": video.get("width"),
        "height": video.get("height"),
        "fps": video.get("r_frame_rate"),
        "video_codec": video.get("codec_name"),
        "audio_codec": audio.get("codec_name") if audio else None,
    }

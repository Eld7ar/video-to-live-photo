"""Create and validate an Apple Live Photo pair on Windows/Linux/macOS.

The pipeline uses FFmpeg for media preparation and ExifTool for Apple metadata.
The cross-platform backend writes the shared asset identifier. A native Apple
backend can be added later for the optional timed still-image-time track.
"""
from __future__ import annotations

import base64
import json
import shutil
import subprocess
import tempfile
import uuid
import zipfile
from pathlib import Path
from typing import Callable

from PIL import Image
from pillow_heif import register_heif_opener

from .video_info import ToolError, duration, find_tool, probe_video, run_command, stream

register_heif_opener()

Progress = Callable[[int, str], None]

# Tiny JPEG containing an Apple MakerNotes block. ExifTool can copy this block
# into the extracted cover before updating its ContentIdentifier. ExifTool does
# not create an Apple MakerNotes block from an empty file on its own.
_DONOR_MAKERNOTE_JPEG_B64 = (
    "/9j/4AAQSkZJRgABAQAASABIAAD/4QCeRXhpZgAATU0AKgAAAAgAAYdpAAQAAAABAAAAGgAAAAAABJJ8AAcAAABFAAAAUKABAAMAAAABAAEAAKACAAQAAAABAAAAAqADAAQAAAABAAAAAgAAAABBcHBsZSBpT1MAAAFNTQABABEAAgAAACUAAAAgAAAAADAwMDAwMDAwLTAwMDAtMDAwMC0wMDAwLTAwMDAwMDAwMDAwMAAA/8AAEQgAAgACAwEiAAIRAQMRAf/EAB8AAAEFAQEBAQEBAAAAAAAAAAABAgMEBQYHCAkKC//EALUQAAIBAwMCBAMFBQQEAAABfQECAwAEEQUSITFBBhNRYQcicRQygZGhCCNCscEVUtHwJDNicoIJChYXGBkaJSYnKCkqNDU2Nzg5OkNERUZHSElKU1RVVldYWVpjZGVmZ2hpanN0dXZ3eHl6g4SFhoeIiYqSk5SVlpeYmZqio6Slpqeoqaqys7S1tre4ubrCw8TFxsfIycrS09TV1tfY2drh4uPk5ebn6Onq8fLz9PX29/j5+v/EAB8BAAMBAQEBAQEBAQEAAAAAAAABAgMEBQYHCAkKC//EALURAAIBAgQEAwQHBQQEAAECdwABAgMRBAUhMQYSQVEHYXETIjKBCBRCkaGxwQkjM1LwFWJy0QoWJDThJfEXGBkaJicoKSo1Njc4OTpDREVGR0hJSlNUVVZXWFlaY2RlZmdoaWpzdHV2d3h5eoKDhIWGh4iJipKTlJWWl5iZmqKjpKWmp6ipqrKztLW2t7i5usLDxMXGx8jJytLT1NXW19jZ2uLj5OXm5+jp6vLz9PX29/j5+v/bAEMAAgICAgICAwICAwUDAwMFBgUFBQUGCAYGBgYGCAoICAgICAgKCgoKCgoKCgwMDAwMDA4ODg4ODw8PDw8PDw8PD//bAEMBAgMDBAQEBwQEBxALCQsQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEP/dAAQAAf/aAAwDAQACEQMRAD8A/fyiiigD/9k="
)


def _noop(_: int, __: str) -> None:
    pass


def _safe_stem(path: Path) -> str:
    cleaned = "".join(c if c.isalnum() or c in "-_" else "_" for c in path.stem)
    return cleaned.strip("._")[:80] or "live_photo"


def _exiftool() -> str:
    tool = find_tool("exiftool")
    if not tool:
        raise ToolError(
            "ExifTool was not found. Install it from https://exiftool.org/ "
            "and restart the application."
        )
    return tool


def _ffmpeg() -> str:
    tool = find_tool("ffmpeg")
    if not tool:
        raise ToolError("FFmpeg was not found. Install FFmpeg and restart the application.")
    return tool


def _make_heic(png_path: Path, output_path: Path) -> None:
    try:
        image = Image.open(png_path).convert("RGB")
        image.save(output_path, format="HEIF", quality=95)
    except Exception as exc:  # pillow-heif errors vary between versions
        raise ToolError(f"Could not create HEIC cover image: {exc}") from exc


def _stamp_image(image_path: Path, asset_id: str) -> None:
    tool = _exiftool()
    with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as donor_file:
        donor_file.write(base64.b64decode(_DONOR_MAKERNOTE_JPEG_B64))
        donor_path = Path(donor_file.name)
    try:
        # First transplant a real Apple MakerNotes block, then update the
        # identifier inside it. This works for JPEG and HEIC on Windows.
        for command in (
            [tool, "-overwrite_original", "-tagsFromFile", str(donor_path), "-MakerNotes", str(image_path)],
            [tool, "-overwrite_original", f"-MakerNotes:ContentIdentifier={asset_id}", str(image_path)],
        ):
            result = subprocess.run(command, capture_output=True, text=True, check=False)
            if result.returncode != 0:
                raise ToolError(f"Could not stamp the cover image metadata: {result.stderr.strip()}")
    finally:
        donor_path.unlink(missing_ok=True)


def _stamp_video(video_path: Path, asset_id: str) -> None:
    tool = _exiftool()
    result = subprocess.run(
        [tool, "-overwrite_original", f"-Keys:ContentIdentifier={asset_id}", str(video_path)],
        capture_output=True, text=True, check=False,
    )
    if result.returncode != 0:
        raise ToolError(f"Could not stamp the video metadata: {result.stderr.strip()}")


def _prepare_movie(input_path: Path, output_path: Path, start: float, clip_duration: float,
                   keep_audio: bool, exact: bool) -> None:
    ffmpeg = _ffmpeg()
    info = probe_video(input_path)
    video = stream(info, "video") or {}
    audio = stream(info, "audio") if keep_audio else None
    codec = video.get("codec_name")
    copy_video = codec in {"h264", "hevc", "mjpeg", "prores"} and not exact
    command = [ffmpeg, "-y", "-v", "error", "-ss", f"{start:.6f}", "-i", str(input_path),
               "-t", f"{clip_duration:.6f}", "-map", "0:v:0"]
    if audio:
        command += ["-map", "0:a:0"]
    if copy_video:
        command += ["-c:v", "copy"]
    else:
        command += ["-c:v", "libx264", "-crf", "12", "-preset", "medium", "-pix_fmt", "yuv420p"]
    if audio:
        if audio.get("codec_name") in {"aac", "alac", "pcm_s16le", "pcm_s16be", "pcm_s24le", "pcm_s24be"}:
            command += ["-c:a", "copy"]
        else:
            command += ["-c:a", "aac", "-b:a", "256k"]
    command += ["-avoid_negative_ts", "make_zero", "-f", "mov", str(output_path)]
    run_command(command)


def _extract_cover(movie_path: Path, output_path: Path, frame_time: float, heic: bool) -> None:
    ffmpeg = _ffmpeg()
    with tempfile.TemporaryDirectory(prefix="live-photo-cover-") as temp:
        png_path = Path(temp) / "cover.png"
        run_command([ffmpeg, "-y", "-v", "error", "-ss", f"{frame_time:.6f}",
                     "-i", str(movie_path), "-frames:v", "1", "-update", "1", str(png_path)])
        if not png_path.exists():
            raise ToolError("FFmpeg could not extract the cover frame.")
        if heic:
            _make_heic(png_path, output_path)
        else:
            Image.open(png_path).convert("RGB").save(output_path, format="JPEG", quality=95, optimize=True)


def create_pvt_package(image_path: Path, movie_path: Path, package_path: Path) -> Path:
    """Create an Apple-style .pvt package containing the paired assets.

    A .pvt is a directory package, not a normal ZIP. Its metadata.plist helps
    Apple Photos treat the two files as one Live Photo when the package is
    handed to an Apple device by a file-transfer app.
    """
    if package_path.exists():
        shutil.rmtree(package_path) if package_path.is_dir() else package_path.unlink()
    package_path.mkdir(parents=True, exist_ok=True)
    shutil.copy2(image_path, package_path / image_path.name)
    shutil.copy2(movie_path, package_path / movie_path.name)
    (package_path / "metadata.plist").write_text(
        """<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n"
        "<!DOCTYPE plist PUBLIC \"-//Apple//DTD PLIST 1.0//EN\" "
        "\"http://www.apple.com/DTDs/PropertyList-1.0.dtd\">\n"
        "<plist version=\"1.0\"><dict>\n"
        "<key>PFVideoComplementMetadataVersionKey</key><string>1</string>\n"
        "</dict></plist>\n""",
        encoding="utf-8",
    )
    return package_path


def create_pvt_package(image_path: Path, movie_path: Path, package_path: Path) -> Path:
    """Create an Apple-style .pvt package containing the paired assets."""
    if package_path.exists():
        if package_path.is_dir():
            shutil.rmtree(package_path)
        else:
            package_path.unlink()
    package_path.mkdir(parents=True, exist_ok=True)
    shutil.copy2(image_path, package_path / image_path.name)
    shutil.copy2(movie_path, package_path / movie_path.name)
    plist = '''<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>PFVideoComplementMetadataVersionKey</key><string>1</string>
</dict></plist>
'''
    (package_path / "metadata.plist").write_text(plist, encoding="utf-8")
    return package_path


def validate_pair(image_path: Path, movie_path: Path) -> dict:
    """Read metadata back and return a JSON-serializable validation report."""
    tool = _exiftool()
    def metadata(path: Path) -> dict:
        result = run_command([tool, "-j", "-G1", "-ee", str(path)])
        return json.loads(result.stdout)[0]
    image_meta = metadata(image_path)
    movie_meta = metadata(movie_path)
    image_id = next((v for k, v in image_meta.items() if k.endswith(":ContentIdentifier")), None)
    movie_id = next((v for k, v in movie_meta.items() if k.endswith(":ContentIdentifier")), None)
    return {
        "image_exists": image_path.is_file(),
        "movie_exists": movie_path.is_file(),
        "image_content_identifier": image_id,
        "movie_content_identifier": movie_id,
        "identifiers_match": bool(image_id and image_id == movie_id),
        "same_basename": image_path.stem == movie_path.stem,
        "still_image_time_present": any("StillImageTime" in k for k in movie_meta),
    }


def convert(input_path: Path, output_dir: Path, start: float = 0.0, clip_duration: float = 3.0,
            frame_time: float | None = None, keep_audio: bool = True, heic: bool = True,
            exact: bool = False, output_name: str | None = None, progress: Progress = _noop) -> dict:
    """Convert one video into a Live Photo pair and a ZIP archive."""
    input_path = Path(input_path)
    output_dir = Path(output_dir)
    if not input_path.is_file():
        raise ToolError("Please choose an existing video file.")
    source_info = probe_video(input_path)
    source_duration = duration(source_info)
    if source_duration <= 0:
        raise ToolError("The video duration must be greater than zero.")
    if start < 0 or start >= source_duration:
        raise ToolError(f"Start time must be between 0 and {source_duration:.2f} seconds.")
    clip_duration = min(float(clip_duration), source_duration - start)
    if clip_duration <= 0:
        raise ToolError("The selected clip duration must be greater than zero.")
    frame_time = clip_duration / 2 if frame_time is None else float(frame_time)
    if frame_time < 0 or frame_time > clip_duration:
        raise ToolError("Cover frame time must be inside the selected clip.")

    output_dir.mkdir(parents=True, exist_ok=True)
    name = _safe_stem(Path(output_name)) if output_name else _safe_stem(input_path)
    target_dir = output_dir / name
    target_dir.mkdir(parents=True, exist_ok=True)
    movie_path = target_dir / f"{name}.MOV"
    image_path = target_dir / f"{name}.HEIC" if heic else target_dir / f"{name}.JPG"
    zip_path = output_dir / f"{name}.zip"
    pvt_path = output_dir / f"{name}.pvt"
    asset_id = str(uuid.uuid4()).upper()

    progress(5, "Preparing the selected video…")
    _prepare_movie(input_path, movie_path, start, clip_duration, keep_audio, exact)
    progress(50, "Extracting the cover frame…")
    _extract_cover(movie_path, image_path, frame_time, heic)
    progress(72, "Writing Live Photo metadata…")
    _stamp_image(image_path, asset_id)
    _stamp_video(movie_path, asset_id)
    progress(86, "Validating the output pair…")
    report = validate_pair(image_path, movie_path)
    report.update({"asset_id": asset_id, "source": str(input_path), "start": start,
                   "duration": clip_duration, "frame_time": frame_time, "heic": heic})
    if not report["identifiers_match"] or not report["same_basename"]:
        raise ToolError("Output validation failed: the image and video are not linked correctly.")
    (target_dir / "info.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    progress(90, "Creating Apple import package…")
    create_pvt_package(image_path, movie_path, pvt_path)
    progress(94, "Creating the ZIP archive…")
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.write(image_path, image_path.name)
        archive.write(movie_path, movie_path.name)
        archive.write(target_dir / "info.json", "info.json")
    progress(100, "Done")
    return {"directory": target_dir, "image": image_path, "movie": movie_path,
            "zip": zip_path, "pvt": pvt_path, "report": report}

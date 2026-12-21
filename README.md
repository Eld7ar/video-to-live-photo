# Video to Live Photo

A local Windows desktop app that turns a short video into an Apple Live Photo pair. Videos stay on your machine: there is no server, no upload, and no account.

The app produces a linked `.HEIC + .MOV` pair, a ZIP archive, and an Apple-style `.pvt` bundle for moving the result to an iPhone as one item.

## What it does

- Pick an MP4/MOV (or any FFmpeg-supported video).
- Choose a start time, clip length and cover-frame time.
- Keep or remove the audio.
- Render the cover frame as HEIC.
- Write a shared Apple Content Identifier into the still image and the video.
- Create an Apple-style `.pvt` package containing both files and `metadata.plist`.
- Validate the identifiers and create a ZIP with the pair.
- Everything runs locally on Windows.

## Requirements

- Windows 10/11
- Python 3.12+
- FFmpeg (`ffmpeg` and `ffprobe` on `PATH`)
- ExifTool (`exiftool` on `PATH`)
- Python packages from [`requirements.txt`](requirements.txt): `Pillow`, `pillow-heif`, `pytest`

## Run from source

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python main.py
```

`run_app.bat` starts the app with the existing `.venv` if one is present:

```powershell
.\run_app.bat
```

## Tests

```powershell
.venv\Scripts\python.exe -m pytest -q
```

The tests cover file-name sanitising and FFprobe output parsing. The GitHub Actions workflow in [`.github/workflows/tests.yml`](.github/workflows/tests.yml) runs the same suite on Ubuntu with Python 3.12.

## Output

Each conversion is saved under `output/<video-name>/`:

```text
<video-name>.HEIC
<video-name>.MOV
info.json
```

A ZIP containing the pair and `info.json` is written under `output/`, and an Apple-style `.pvt` package is written beside it. When transferring to an iPhone, try sharing or importing the `.pvt` package itself instead of sending the HEIC and MOV separately.

## How it works

1. `ffprobe` reads the source video; `ffmpeg` trims and remuxes the clip to MOV and extracts the cover frame.
2. The cover is converted to HEIC with `pillow-heif`.
3. ExifTool writes the same asset identifier into the HEIC (`Apple:ContentIdentifier`) and the MOV (`Keys:ContentIdentifier`), using a small donor MakerNotes block so Apple's metadata layout is preserved.
4. `tools/create_pvt_package.py` builds the `.pvt` folder with `metadata.plist`.
5. The pair and identifiers are validated, then zipped.

## Important technical note

An Apple Live Photo is a pair of files, not a single video. The still image and MOV share an asset identifier. This project writes the shared identifiers cross-platform and packages the pair for transfer. The Apple-specific timed `still-image-time` metadata track and wider iPhone Photos compatibility testing remain follow-up work.

## Project layout

```text
main.py                      app entry point
app/
  gui.py                     Tkinter desktop UI
  live_photo.py              conversion pipeline (probe, trim, cover, metadata, zip, pvt)
  video_info.py              FFmpeg/ExifTool discovery and ffprobe helpers
tests/
  test_live_photo.py
  test_video_info.py
tools/
  create_pvt_package.py
.github/workflows/tests.yml
```

## Roadmap

- [x] Local desktop UI
- [x] Video probing with `ffprobe`
- [x] Trim/remux with FFmpeg
- [x] HEIC cover generation
- [x] Shared asset identifier metadata
- [x] Output validation and ZIP packaging
- [x] Apple-style `.pvt` import package
- [x] Unit tests and CI workflow
- [ ] Apple timed `still-image-time` track
- [ ] iPhone Photos compatibility test on more devices
- [ ] Windows EXE packaging with bundled FFmpeg and ExifTool
- [ ] Arabic/English language switch

## License

MIT — see [LICENSE](LICENSE).
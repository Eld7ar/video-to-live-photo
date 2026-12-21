"""Create an Apple video-complement (.pvt) package from a paired HEIC/JPG + MOV."""
from __future__ import annotations

import shutil
import sys
from pathlib import Path


def create(image: Path, movie: Path, destination: Path) -> Path:
    if not image.is_file() or not movie.is_file():
        raise FileNotFoundError("Both the image and MOV must exist")
    if destination.exists():
        if destination.is_dir():
            shutil.rmtree(destination)
        else:
            destination.unlink()
    destination.mkdir(parents=True)
    shutil.copy2(image, destination / image.name)
    shutil.copy2(movie, destination / movie.name)
    (destination / "metadata.plist").write_text(
        '''<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>PFVideoComplementMetadataVersionKey</key><string>1</string>
</dict></plist>
''',
        encoding="utf-8",
    )
    return destination


if __name__ == "__main__":
    if len(sys.argv) != 4:
        raise SystemExit("usage: create_pvt_package.py IMAGE MOV DESTINATION.pvt")
    print(create(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])))

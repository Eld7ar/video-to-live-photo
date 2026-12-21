from pathlib import Path

from app.live_photo import _safe_stem


def test_safe_stem_removes_path_characters():
    assert _safe_stem(Path("my video (1).mp4")) == "my_video__1"


def test_safe_stem_has_fallback():
    assert _safe_stem(Path("...mp4")) == "live_photo"

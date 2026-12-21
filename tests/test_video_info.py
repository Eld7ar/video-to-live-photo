from app.video_info import duration, stream, summary


def test_video_info_helpers():
    info = {
        "format": {"duration": "4.5"},
        "streams": [
            {"codec_type": "video", "codec_name": "h264", "width": 1280, "height": 720,
             "r_frame_rate": "30/1"},
            {"codec_type": "audio", "codec_name": "aac"},
        ],
    }
    assert duration(info) == 4.5
    assert stream(info, "video")["codec_name"] == "h264"
    assert summary(info) == {
        "duration": 4.5, "width": 1280, "height": 720, "fps": "30/1",
        "video_codec": "h264", "audio_codec": "aac",
    }

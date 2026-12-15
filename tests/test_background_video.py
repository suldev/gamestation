from pathlib import Path
import shutil
import subprocess

import pytest
from PySide6.QtCore import QRect, QSize

from launcher import (
    cached_background_path,
    even_size,
    parse_progress_seconds,
    probe_video_duration,
    probe_video_size,
    rescale_video_arguments,
)
from main import cover_source_rect

requires_ffmpeg = pytest.mark.skipif(
    shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None,
    reason="ffmpeg and ffprobe are required",
)


def test_even_size_rounds_down_odd_dimensions() -> None:
    assert even_size(1921, 1081) == (1920, 1080)
    assert even_size(1280, 720) == (1280, 720)


def test_rescale_arguments_cover_and_crop_to_target() -> None:
    arguments = rescale_video_arguments("in.webm", "out.mp4", (1920, 1080))

    assert "scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080" in arguments
    assert arguments[-1] == "out.mp4"
    assert "-an" in arguments
    assert arguments[arguments.index("-progress") + 1] == "pipe:1"


@pytest.mark.parametrize(
    ("line", "seconds"),
    [
        ("out_time_us=2500000\n", 2.5),
        ("out_time_us=-9223372036854775807", 0),
        ("out_time_us=N/A", None),
        ("out_time_ms=2500000", None),
        ("frame=12", None),
        ("progress=continue", None),
    ],
)
def test_parse_progress_seconds(line: str, seconds: float | None) -> None:
    assert parse_progress_seconds(line) == seconds


def test_cached_background_path_is_under_user_cache() -> None:
    path = cached_background_path()

    assert path.parent == Path.home() / ".cache" / "gamestation"
    assert path.suffix == ".mp4"


def test_cover_source_rect_crops_wider_image_horizontally() -> None:
    assert cover_source_rect(QSize(400, 100), QSize(100, 100)) == QRect(150, 0, 100, 100)


def test_cover_source_rect_crops_taller_image_vertically() -> None:
    assert cover_source_rect(QSize(100, 400), QSize(100, 100)) == QRect(0, 150, 100, 100)


def test_cover_source_rect_matching_aspect_uses_whole_image() -> None:
    assert cover_source_rect(QSize(160, 90), QSize(1920, 1080)) == QRect(0, 0, 160, 90)


@requires_ffmpeg
def test_probe_reports_size_and_rescale_produces_target_size(tmp_path: Path) -> None:
    source = tmp_path / "source.mp4"
    destination = tmp_path / "out.mp4"
    subprocess.run(
        [
            "ffmpeg", "-loglevel", "error", "-f", "lavfi",
            "-i", "testsrc=size=320x180:rate=10:duration=1",
            "-pix_fmt", "yuv420p", str(source),
        ],
        check=True,
    )

    assert probe_video_size(source) == (320, 180)
    assert probe_video_duration(source) == pytest.approx(1.0, abs=0.2)

    subprocess.run(
        ["ffmpeg", *rescale_video_arguments(source, destination, (200, 200))],
        check=True,
    )

    assert probe_video_size(destination) == (200, 200)

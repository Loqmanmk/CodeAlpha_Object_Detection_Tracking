from pathlib import Path

import numpy as np
import pytest

from tracker.config import SourceConfig
from tracker.core.errors import SourceError
from tracker.core.interfaces import VideoSource
from tracker.core.sources import FileSource, StreamSource, create_source
from tracker.core.sources.base import resize_to_width


def test_file_source_reads_every_frame_with_video_timestamps(synthetic_video: Path) -> None:
    with FileSource(synthetic_video) as source:
        frames = list(source.frames())

    assert isinstance(source, VideoSource)
    assert len(frames) == 10
    assert [f.index for f in frames] == list(range(10))
    assert frames[3].timestamp == pytest.approx(0.3)
    assert (frames[0].width, frames[0].height) == (320, 240)


def test_resize_keeps_aspect_ratio(synthetic_video: Path) -> None:
    with FileSource(synthetic_video, resize_width=160) as source:
        first = next(source.frames())

    assert (first.width, first.height) == (160, 120)


def test_resize_never_upscales() -> None:
    image = np.zeros((48, 64, 3), dtype=np.uint8)

    assert resize_to_width(image, 640) is image
    assert resize_to_width(image, None) is image


def test_frame_skip_keeps_original_indices_and_reports_effective_fps(
    synthetic_video: Path,
) -> None:
    with FileSource(synthetic_video, frame_skip=2) as source:
        frames = list(source.frames())
        fps = source.fps

    assert [f.index for f in frames] == [0, 3, 6, 9]
    assert fps == pytest.approx(10 / 3)


def test_missing_file_fails_fast(tmp_path: Path) -> None:
    with pytest.raises(SourceError, match="not found"):
        FileSource(tmp_path / "missing.mp4")


def test_unreadable_file_fails_fast(tmp_path: Path) -> None:
    bogus = tmp_path / "not_a_video.mp4"
    bogus.write_bytes(b"definitely not a video")

    with pytest.raises(SourceError, match="Could not open"):
        FileSource(bogus)


def test_close_is_idempotent_and_stops_iteration(synthetic_video: Path) -> None:
    source = FileSource(synthetic_video)
    source.close()
    source.close()

    assert list(source.frames()) == []
    assert source.fps is None


@pytest.mark.parametrize("url", ["file:///etc/passwd", "ftp://host/video", "rtsp://"])
def test_stream_source_rejects_disallowed_urls(url: str) -> None:
    with pytest.raises(SourceError, match="rtsp://"):
        StreamSource(url)


def test_factory_builds_file_source(synthetic_video: Path) -> None:
    source = create_source(SourceConfig(kind="file", path=synthetic_video, resize_width=None))
    try:
        assert isinstance(source, FileSource)
    finally:
        source.close()


def test_factory_explains_browser_source_is_web_only() -> None:
    with pytest.raises(SourceError, match="web dashboard"):
        create_source(SourceConfig(kind="browser"))

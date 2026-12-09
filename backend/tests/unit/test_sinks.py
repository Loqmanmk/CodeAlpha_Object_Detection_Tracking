from pathlib import Path

import cv2
import pytest

from tests.fakes import blank_frame
from tracker.core.errors import SinkError
from tracker.core.interfaces import FrameSink
from tracker.core.sinks import VideoFileSink, WindowSink, gui_available


def test_video_file_sink_writes_a_readable_video(tmp_path: Path) -> None:
    path = tmp_path / "nested" / "out.mp4"
    sink = VideoFileSink(path, fps=10)
    for value in (0, 128, 255):
        sink.write(blank_frame(160, 120, value))
    sink.close()
    sink.close()  # idempotent

    assert isinstance(sink, FrameSink)
    assert sink.frames_written == 3
    capture = cv2.VideoCapture(str(path))
    try:
        assert int(capture.get(cv2.CAP_PROP_FRAME_COUNT)) == 3
        assert int(capture.get(cv2.CAP_PROP_FRAME_WIDTH)) == 160
    finally:
        capture.release()


def test_frames_of_another_size_are_resized(tmp_path: Path) -> None:
    sink = VideoFileSink(tmp_path / "out.mp4", fps=10)
    sink.write(blank_frame(160, 120))
    sink.write(blank_frame(320, 240))
    sink.close()

    assert sink.frames_written == 2


def test_no_frames_means_no_file(tmp_path: Path) -> None:
    sink = VideoFileSink(tmp_path / "out.mp4")
    sink.close()

    assert not (tmp_path / "out.mp4").exists()


@pytest.mark.skipif(gui_available(), reason="only meaningful with headless OpenCV")
def test_window_sink_explains_it_is_unavailable_in_docker() -> None:
    with pytest.raises(SinkError, match="outputs folder"):
        WindowSink()

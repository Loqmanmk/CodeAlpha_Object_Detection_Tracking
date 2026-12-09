import threading

import cv2
import numpy as np
import pytest

from tests.fakes import FakeSource, blank_frame
from tracker.core.interfaces import FrameSink, VideoSource
from tracker.core.sinks import MjpegStreamSink
from tracker.core.sources import BrowserWebSocketSource, PacedSource


def jpeg(width: int = 320, height: int = 240, value: int = 128) -> bytes:
    ok, buffer = cv2.imencode(".jpg", blank_frame(width, height, value))
    assert ok
    return buffer.tobytes()


class TestBrowserWebSocketSource:
    def test_is_a_video_source(self) -> None:
        assert isinstance(BrowserWebSocketSource(), VideoSource)

    def test_pushed_frames_are_yielded_in_order(self) -> None:
        source = BrowserWebSocketSource(resize_width=None)
        frames = source.frames()

        assert source.push_jpeg(jpeg(value=10))
        first = next(frames)
        assert source.push_jpeg(jpeg(value=200))
        second = next(frames)

        assert (first.index, second.index) == (0, 1)
        assert first.image.mean() < second.image.mean()
        assert second.timestamp >= first.timestamp
        source.close()

    def test_only_the_newest_frame_is_kept(self) -> None:
        source = BrowserWebSocketSource(resize_width=None)
        source.push_jpeg(jpeg(value=10))
        source.push_jpeg(jpeg(value=250))

        frame = next(source.frames())

        assert frame.image.mean() > 200
        source.close()

    def test_large_frames_are_resized(self) -> None:
        source = BrowserWebSocketSource(resize_width=160)
        source.push_jpeg(jpeg(640, 480))

        assert next(source.frames()).image.shape[:2] == (120, 160)
        source.close()

    @pytest.mark.parametrize(
        "payload",
        [b"", b"not a jpeg at all", b"\xff\xd8\xff" + b"garbage" * 10],
        ids=["empty", "not-jpeg", "corrupt-jpeg"],
    )
    def test_invalid_payloads_are_rejected(self, payload: bytes) -> None:
        source = BrowserWebSocketSource()

        assert not source.push_jpeg(payload)
        assert source.rejected == 1

    def test_oversized_payload_and_dimensions_are_rejected(self) -> None:
        assert not BrowserWebSocketSource(max_frame_bytes=10_000).push_jpeg(
            np.random.default_rng(0).bytes(20_000)
        )
        assert not BrowserWebSocketSource(max_dimension=100).push_jpeg(jpeg(320, 240))

    def test_close_ends_iteration_and_ignores_later_frames(self) -> None:
        source = BrowserWebSocketSource(poll_interval=0.01)
        done = threading.Event()

        def consume() -> None:
            list(source.frames())
            done.set()

        thread = threading.Thread(target=consume)
        thread.start()
        source.close()
        thread.join(timeout=2)

        assert done.is_set()
        assert not source.push_jpeg(jpeg())


class TestPacedSource:
    def test_sleeps_to_match_the_source_rate(self) -> None:
        now = [0.0]
        sleeps: list[float] = []

        def sleep(seconds: float) -> None:
            sleeps.append(seconds)
            now[0] += seconds

        paced = PacedSource(FakeSource(count=4), clock=lambda: now[0], sleep=sleep)  # 10 FPS

        assert len(list(paced.frames())) == 4
        assert sleeps == pytest.approx([0.1, 0.1, 0.1])

    def test_never_sleeps_when_processing_is_slower(self) -> None:
        now = [0.0]
        sleeps: list[float] = []

        def clock() -> float:
            now[0] += 0.5  # every read takes longer than a frame interval
            return now[0]

        paced = PacedSource(FakeSource(count=3), clock=clock, sleep=sleeps.append)
        list(paced.frames())

        assert sleeps == []

    def test_delegates_fps_and_close(self) -> None:
        inner = FakeSource()
        paced = PacedSource(inner)

        with paced:
            assert paced.fps == 10.0
        assert inner.closed
        assert isinstance(paced, VideoSource)


class TestMjpegStreamSink:
    def test_is_a_frame_sink(self) -> None:
        assert isinstance(MjpegStreamSink(), FrameSink)

    def test_every_viewer_gets_the_frame(self) -> None:
        sink = MjpegStreamSink()
        a, b = sink.subscribe(), sink.subscribe()

        sink.write(blank_frame())

        for viewer in (a, b):
            data = viewer.get(timeout=1)
            assert data is not None
            assert data.startswith(b"\xff\xd8")

    def test_late_viewer_receives_the_latest_frame_immediately(self) -> None:
        sink = MjpegStreamSink()
        sink.write(blank_frame(value=10))
        sink.write(blank_frame(value=200))
        sink.close()

        viewer = sink.subscribe()

        assert viewer.get(timeout=1) == sink.latest
        assert sink.closed

    def test_slow_viewer_only_keeps_the_newest_frame(self) -> None:
        sink = MjpegStreamSink()
        viewer = sink.subscribe()
        for value in (10, 120, 250):
            sink.write(blank_frame(value=value))

        assert viewer.get(timeout=1) == sink.latest
        assert viewer.get(timeout=0.05) is None

    def test_unsubscribe(self) -> None:
        sink = MjpegStreamSink()
        viewer = sink.subscribe()
        viewer.close()
        viewer.close()

        sink.write(blank_frame())

        assert sink.viewer_count == 0
        assert viewer.get(timeout=0.05) is None

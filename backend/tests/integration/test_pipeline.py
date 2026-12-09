from pathlib import Path

import pytest

from tests.fakes import FakeDetector, FakeSource, ListSink
from tracker.config import PipelineConfig, RenderingConfig
from tracker.core.domain import Frame
from tracker.core.pipeline import Pipeline, PipelineBuilder
from tracker.core.rendering import OpenCvRenderer


def _pipeline(source: FakeSource, sink: ListSink, detector: FakeDetector | None = None) -> Pipeline:
    return Pipeline(
        source,
        detector or FakeDetector(),
        OpenCvRenderer(RenderingConfig()),
        sinks=[sink],
    )


def test_every_frame_flows_through_every_stage() -> None:
    source, sink, detector = FakeSource(count=3), ListSink(), FakeDetector()

    summary = _pipeline(source, sink, detector).run()

    assert summary.frames == 3
    assert summary.detections == 3
    assert detector.calls == 3
    assert len(sink.frames) == 3
    assert all(frame.any() for frame in sink.frames), "boxes should be drawn"
    assert source.closed
    assert sink.closed
    assert not summary.stopped_early


def test_max_frames_limits_processing() -> None:
    sink = ListSink()

    summary = _pipeline(FakeSource(count=5), sink).run(max_frames=2)

    assert summary.frames == 2
    assert len(sink.frames) == 2


def test_stop_ends_the_run_and_releases_resources() -> None:
    source = FakeSource(count=5)

    class StopAfterFirst(ListSink):
        def write(self, frame: Frame) -> None:
            super().write(frame)
            pipeline.stop()

    sink = StopAfterFirst()
    pipeline = _pipeline(source, sink)
    summary = pipeline.run()

    assert summary.frames == 1
    assert summary.stopped_early
    assert source.closed
    assert sink.closed


def test_resources_are_released_when_a_stage_fails() -> None:
    class Boom(FakeDetector):
        def detect(self, frame: Frame) -> list:  # type: ignore[type-arg]
            raise RuntimeError("model crashed")

    source, sink = FakeSource(), ListSink()

    with pytest.raises(RuntimeError, match="model crashed"):
        _pipeline(source, sink, Boom()).run()

    assert source.closed
    assert sink.closed


def test_builder_wires_injected_components_and_warms_up(tmp_path: Path) -> None:
    detector, sink = FakeDetector(), ListSink()

    pipeline = (
        PipelineBuilder.from_config(PipelineConfig(), tmp_path)
        .with_source(FakeSource(count=2))
        .with_detector(detector)
        .add_sink(sink)
        .build()
    )
    pipeline.run()

    assert detector.warmed_up
    assert len(sink.frames) == 2


def test_builder_closes_source_if_detector_creation_fails(tmp_path: Path) -> None:
    class BrokenWarmup(FakeDetector):
        def warmup(self) -> None:
            raise RuntimeError("no weights")

    source = FakeSource()

    with pytest.raises(RuntimeError, match="no weights"):
        (
            PipelineBuilder.from_config(PipelineConfig(), tmp_path)
            .with_source(source)
            .with_detector(BrokenWarmup())
            .build()
        )

    assert source.closed
